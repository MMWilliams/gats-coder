"""Verify real screenshot pixels reach the installed local vision model."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ledger.browser import Browser, LocalOllama
from ledger.llm import extract_json

DRAW = """() => {
    const canvas = document.createElement('canvas');
    canvas.width = 400; canvas.height = 200;
    document.body.appendChild(canvas);
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = 'white'; ctx.fillRect(0, 0, 400, 200);
    ctx.fillStyle = 'red'; ctx.fillRect(40, 40, 100, 100);
    ctx.fillStyle = 'blue'; ctx.beginPath();
    ctx.arc(280, 90, 50, 0, Math.PI * 2); ctx.fill();
    return true;
}"""


def main():
    model = LocalOllama()
    model.preflight()
    assert model.vision, "Selected model lacks vision"
    with tempfile.TemporaryDirectory(prefix="ledger-browser-vision-") as output:
        with Browser(Path(output), headless=True) as browser:
            browser.call("browser_navigate", {"url": "about:blank"})
            browser.call("browser_evaluate", {"function": DRAW})
            shot = browser.call("browser_take_screenshot", {"scale": "css"})
            assert shot["images"], "No screenshot pixels returned"
            result = model.chat([
                {"role": "user", "content": "Inspect the screenshot. Return only a JSON object with left_shape and right_shape, each naming the color and shape on that side."},
                {"role": "assistant", "content": "", "tool_calls": [{"function": {
                    "name": "browser_take_screenshot", "arguments": {"scale": "css"}}}]},
                {"role": "tool", "tool_name": "browser_take_screenshot",
                 "content": "Screenshot attached.", "images": shot["images"]},
            ], [])
            answer = result.get("content", "").lower()
            print(answer)
            assert extract_json(answer) == {"left_shape": "red square", "right_shape": "blue circle"}, answer
    print("PASS: real browser screenshot understood through the local native tool response.")


if __name__ == "__main__":
    main()
