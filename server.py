"""Gemini 圖片生成 MCP server（給桌面版 Claude 使用）— agy CLI 版

不直接呼叫 Gemini API，而是透過 Antigravity 的 agy CLI（`agy -p`）畫圖，
所以用的是你登入 agy 那個 Google 帳號的方案額度（例如 Google AI Pro），不需要 API key。

提供三個工具：
  - generate_image：用文字描述生成圖片
  - edit_image：拿一張現有圖片，依照文字指示修改
  - check_quota：查看 agy 帳號剩餘額度

環境變數（都選填）：
  AGY_PATH                 agy.exe 的完整路徑，預設自動尋找
  AGY_MODEL                agy 用來處理請求的模型，預設 gemini-4-hydrogen-medium
  AGY_TIMEOUT              單次畫圖最多等幾秒，預設 300
  GEMINI_IMAGE_OUTPUT_DIR  圖片存放資料夾，預設 ~/Pictures/gemini
"""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import anyio
from PIL import Image as PILImage

try:  # mcp 2.x
    from mcp.server.mcpserver import Context, Image as MCPImage, MCPServer as FastMCP
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import Context, FastMCP, Image as MCPImage

DEFAULT_MODEL = os.environ.get("AGY_MODEL", "gemini-4-hydrogen-medium")
TIMEOUT = int(os.environ.get("AGY_TIMEOUT", "300"))
OUTPUT_DIR = Path(
    os.environ.get("GEMINI_IMAGE_OUTPUT_DIR", Path.home() / "Pictures" / "gemini")
).expanduser()
PREVIEW_MAX_SIDE = 1024  # 回傳給 Claude 看的預覽圖最長邊，原圖仍以完整解析度存檔
ASPECT_RATIOS = {"1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

mcp = FastMCP("gemini-image")


def _agy() -> str:
    candidates = [
        os.environ.get("AGY_PATH"),
        shutil.which("agy"),
        str(Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "agy" / "bin" / "agy.exe"),
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return c
    raise RuntimeError("找不到 agy CLI。請安裝 Antigravity CLI，或在設定檔 env 裡用 AGY_PATH 指定 agy.exe 的路徑。")


def _safe_name(text: str) -> str:
    text = re.sub(r"[^\w\-]+", "_", text, flags=re.UNICODE).strip("_")
    return text[:40] or "image"


def _preview(path: Path) -> MCPImage:
    img = PILImage.open(path)
    img.thumbnail((PREVIEW_MAX_SIDE, PREVIEW_MAX_SIDE))
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return MCPImage(data=buf.getvalue(), format="jpeg")


async def _call_agy(args: list[str], cwd: Path | None, ctx: Context | None, timeout: int) -> tuple[int, str]:
    """執行 agy，等待期間每 10 秒回報一次進度，避免 Claude 端以為卡住。"""
    result: dict = {}

    async def ping():
        waited = 0
        while True:
            await anyio.sleep(10)
            waited += 10
            if ctx is not None:
                try:
                    await ctx.report_progress(waited, None, f"agy 處理中（{waited} 秒）")
                except Exception:
                    pass

    with anyio.fail_after(timeout + 60):
        async with anyio.create_task_group() as tg:
            tg.start_soon(ping)
            proc = await anyio.run_process(
                [_agy(), *args],
                cwd=str(cwd) if cwd else None,
                stdin=subprocess.DEVNULL,
                check=False,
                creationflags=NO_WINDOW,
            )
            tg.cancel_scope.cancel()
    out = (proc.stdout or b"").decode("utf-8", "replace") + (proc.stderr or b"").decode("utf-8", "replace")
    return proc.returncode, out


def _find_images(workdir: Path, output_text: str, exclude: set[Path]) -> list[Path]:
    found = [p for p in workdir.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS and p.resolve() not in exclude]
    if not found:  # agy 有時存在別處，從回覆文字裡找路徑
        for m in re.finditer(r"([A-Za-z]:[\\/][^\s\"'<>|*?\]\)]+?\.(?:png|jpe?g|webp))", output_text, re.I):
            p = Path(m.group(1))
            if p.is_file() and p.resolve() not in exclude:
                found.append(p)
    seen, uniq = set(), []
    for p in sorted(found, key=lambda x: x.stat().st_mtime):
        if p.resolve() not in seen:
            seen.add(p.resolve())
            uniq.append(p)
    return uniq


async def _run(task: str, aspect_ratio: str | None, model: str | None, name_hint: str,
               filename: str | None, ctx: Context | None, src: Path | None = None):
    if aspect_ratio and aspect_ratio not in ASPECT_RATIOS:
        raise ValueError(f"aspect_ratio 必須是 {sorted(ASPECT_RATIOS)} 其中之一")

    workdir = Path(tempfile.mkdtemp(prefix="agy-img-"))
    try:
        exclude: set[Path] = set()
        if src is not None:
            ref = workdir / f"input{src.suffix.lower()}"
            shutil.copy2(src, ref)
            exclude.add(ref.resolve())

        ar = f" The output image must have a {aspect_ratio} aspect ratio." if aspect_ratio else ""
        prompt = (
            f"{task}{ar}\n"
            "Save the result in the current working directory as output.png. "
            "Only generate and save the image: do not create or change any other files and do not run other commands. "
            "When done, reply with the saved file's full path."
        )
        code, out = await _call_agy(
            ["-p", prompt, "--model", model or DEFAULT_MODEL, "--print-timeout", f"{TIMEOUT}s"],
            workdir, ctx, TIMEOUT,
        )
        images = _find_images(workdir, out, exclude)
        if not images:
            tail = out.strip()[-1500:] or "（agy 沒有輸出）"
            return [f"沒有生成圖片（agy 結束代碼 {code}）。agy 的回覆：\n{tail}"]

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = _safe_name(filename) if filename else f"{stamp}_{_safe_name(name_hint)}"
        saved, previews = [], []
        for i, img in enumerate(images):
            ext = img.suffix.lower()
            dest = OUTPUT_DIR / f"{base}{'' if i == 0 else f'_{i + 1}'}{ext}"
            n = 2
            while dest.exists():
                dest = OUTPUT_DIR / f"{base}_{n}{ext}"
                n += 1
            shutil.move(str(img), dest)
            saved.append(str(dest))
            previews.append(_preview(dest))
        return ["已存檔：\n" + "\n".join(saved), *previews]
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@mcp.tool()
async def generate_image(
    prompt: str,
    aspect_ratio: str | None = None,
    filename: str | None = None,
    model: str | None = None,
    ctx: Context | None = None,
):
    """透過 agy CLI（Antigravity，用使用者的 Google AI 方案額度）依照文字描述生成一張圖片，存到使用者電腦並回傳預覽。通常要 30 秒到 2 分鐘。

    Args:
        prompt: 圖片描述，越具體越好（主體、風格、構圖、光線、色調）。英文通常效果最穩，中文也可以。
        aspect_ratio: 長寬比，例如 "1:1"、"16:9"、"9:16"、"4:3"。不填由模型決定。
        filename: 存檔用的檔名（不含副檔名）。不填會用時間加提示詞自動命名。
        model: 覆寫 agy 使用的模型（例如 gemini-4-neon-medium），通常不用填。
    """
    task = f"Use your image generation tool to create exactly one image. Image description: {prompt}"
    return await _run(task, aspect_ratio, model, prompt, filename, ctx)


@mcp.tool()
async def edit_image(
    image_path: str,
    instruction: str,
    aspect_ratio: str | None = None,
    filename: str | None = None,
    model: str | None = None,
    ctx: Context | None = None,
):
    """透過 agy CLI 修改使用者電腦上的一張圖片（換背景、加東西、改風格等），另存新檔，不會覆蓋原圖。通常要 30 秒到 2 分鐘。

    Args:
        image_path: 原圖在使用者電腦上的完整路徑。
        instruction: 要怎麼改，例如「把背景換成夜晚的東京街頭」。
        aspect_ratio: 輸出長寬比，不填則盡量維持原圖。
        filename: 新檔的檔名（不含副檔名）。
        model: 覆寫 agy 使用的模型，通常不用填。
    """
    src = Path(image_path).expanduser()
    if not src.is_file():
        return [f"找不到檔案：{src}"]
    if src.suffix.lower() not in IMAGE_EXTS:
        return [f"不支援的圖片格式：{src.suffix}（支援 {', '.join(sorted(IMAGE_EXTS))}）"]
    ref = f"input{src.suffix.lower()}"
    task = (
        f"Use your image generation tool to edit the image file {ref} in the current working directory, "
        f"passing it as the reference image. Do not modify {ref} itself. Edit instruction: {instruction}"
    )
    return await _run(task, aspect_ratio, model, f"edit_{src.stem}", filename, ctx, src=src)


@mcp.tool()
async def check_quota() -> str:
    """查看 agy 帳號（Google AI 方案）目前剩餘的額度，以及目前的設定。"""
    code, out = await _call_agy(["usage"], None, None, 60)
    return (
        f"agy 模型：{DEFAULT_MODEL}\n存檔資料夾：{OUTPUT_DIR}\n\n"
        f"額度（Remaining 是剩餘百分比，最後是重置時間 UTC）：\n{out.strip()}"
    )


if __name__ == "__main__":
    mcp.run()
