"""Complete fast Go through Ledger's local model and real browser clicks.

The website's MCTS computer is the opponent. Independent Python rules validate
both sides; they never select a move for Ledger. No hints, undo or state writes.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ledger.browser import LocalOllama
from experiments.browser_chess import result_json
from experiments.browser_speed_chess import speed_browser
from experiments.go_rules import GoPosition

URL = "https://lkforge.com/games/go/"
MODEL = "huihui_ai/qwen3-abliterated:8b"
LETTERS = "ABCDEFGHJKLMNOPQRST"
READ = """() => {
 const size=Number(document.querySelector('#sel-size').value);
 const board=Array(size*size).fill(0);
 for(const el of document.querySelectorAll('#go-stones .stone')) {
   const x=Number(el.getAttribute('cx'))-1,y=Number(el.getAttribute('cy'))-1;
   board[y*size+x]=el.getAttribute('fill')==='url(#goB)'?1:2;
 }
 return {url:location.href,size,board,status:document.querySelector('#status-text').textContent,
  disabled:document.querySelector('#btn-pass').disabled,
  black_captures:Number(document.querySelector('#cnt-black').textContent),
  white_captures:Number(document.querySelector('#cnt-white').textContent),
  events:window.__ledgerGoClicks||[]};
}"""
OBSERVER = """() => {window.__ledgerGoClicks=[]; document.addEventListener('click',e=>{
 const el=e.target.closest('#go-hits .hit, #btn-pass');
 if(el)window.__ledgerGoClicks.push({trusted:e.isTrusted,index:el.dataset.i??null,pass:el.id==='btn-pass'});
},true);return true;}"""


def coord(index, size):
    return "pass" if index is None else LETTERS[index % size] + str(size - index // size)


def terminal(state):
    return state["status"].startswith(("You win by", "The AI wins by", "Draw"))


def checked(browser, name, args):
    response = browser.call(name, args)
    if response["text"].startswith("TOOL ERROR"):
        raise RuntimeError(response["text"])
    return response


def observe(browser):
    state = result_json(checked(browser, "browser_evaluate", {"function": READ}))
    assert state["url"] == URL
    assert len(state["board"]) == state["size"] ** 2
    return state


def settled(browser):
    deadline = time.monotonic() + 40
    while True:
        state = observe(browser)
        if terminal(state) or (not state["disabled"] and state["status"].startswith("Your move")):
            return state
        if time.monotonic() > deadline:
            raise RuntimeError("Go opponent did not complete its turn")
        time.sleep(.1)


def infer_reply(position, state):
    """Infer one opponent move from actual displayed stones, then verify all."""
    if position.game_over:
        assert terminal(state), "Two passes did not end the page game"
    else:
        added = [i for i, value in enumerate(state["board"]) if value == 2 and position.board[i] != 2]
        assert len(added) <= 1, "More than one opponent stone appeared"
        position.play(added[0] if added else None)
    assert position.board == state["board"], "Browser board differs from independent move replay"
    for color, key in ((1,"black_captures"),(2,"white_captures")):
        total = sum(len(entry["captured"]) for entry in position.history if entry["color"] == color)
        assert total == state[key], "Capture counter differs from independent replay"
    assert position.game_over == terminal(state), "Game termination differs"


def choose(model, position, output):
    choices = {coord(i, position.size): i for i in position.legal_moves()}
    board = position.board
    rows = [str(position.size-y).rjust(2)+" "+" ".join(".XO"[v] for v in board[y*position.size:(y+1)*position.size])
            for y in range(position.size)]
    prompt = (f"Play Black (X) to win this {position.size}x{position.size} Go game. White is O. "
        "Chinese area scoring, White +7.5 komi. Connect your groups, make eyes, protect liberties, "
        "capture surrounded enemies and claim territory. Avoid filling your own secure eyes. "
        "Capture dead enemy stones before passing. Pass when no useful moves remain; two consecutive passes end the game. "
        "Choose exactly one listed legal coordinate. No commentary.\n" + "\n".join(rows)
        + "\n   " + " ".join(LETTERS[:position.size])
        + f"\nPrevious consecutive passes: {position.passes}. Ply: {position.ply}."
        + "\nLegal choices: " + ", ".join(choices))
    start = time.monotonic()
    reply = model.request("/api/chat", {"model":model.model, "stream":False,"think":False,
        "keep_alive":"10m", "messages":[{"role":"user","content":prompt}],
        "format":{"type":"object","properties":{"move":{"type":"string","enum":list(choices)}},
                  "required":["move"],"additionalProperties":False},
        "options":{"temperature":.5,"num_ctx":8192,"num_predict":64}})
    elapsed = time.monotonic()-start
    content = reply.get("message",{}).get("content","")
    chosen = json.loads(content)["move"]
    assert chosen in choices, "Model did not select a legal move"
    decision = {"ply":position.ply,"model":model.model,"choice":chosen,"index":choices[chosen],
                "seconds":elapsed,"prompt":prompt,"response":content}
    with (output/"model-decisions.jsonl").open("a",encoding="utf-8") as f:
        f.write(json.dumps(decision)+"\n")
    return choices[chosen], elapsed


def check_chess(path):
    summary = json.loads(path.read_text())
    assert summary["completed"] == 10 and len(summary["games"]) == 10
    assert all(g["verified"] and g["result"] in ("1-0","0-1","1/2-1/2") for g in summary["games"])
    return summary


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--after-chess",type=Path,required=True)
    parser.add_argument("--size",type=int,choices=(9,19),default=9)
    parser.add_argument("--headless",action="store_true")
    parser.add_argument("--max-turns",type=int,default=300)
    args=parser.parse_args()
    check_chess(args.after_chess)
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=False)
    model=LocalOllama(MODEL);model.preflight()
    position=GoPosition(args.size,7.5)
    actions=[];latencies=[]
    with speed_browser(output,headless=args.headless) as browser:
        checked(browser,"browser_navigate",{"url":URL})
        checked(browser,"browser_click",{"target":".go-opts > summary"})
        for target,value in (("#sel-size",str(args.size)),("#sel-level","medium"),("#sel-first","human")):
            checked(browser,"browser_select_option",{"target":target,"values":[value]})
        checked(browser,"browser_click",{"target":".go-opts > summary"})
        checked(browser,"browser_evaluate",{"function":OBSERVER})
        state=settled(browser)
        assert state["board"]==position.board and state["size"]==args.size
        started=time.monotonic()
        for turn in range(1,args.max_turns+1):
            if position.game_over: break
            assert position.turn==1
            move,elapsed=choose(model,position,output);latencies.append(elapsed)
            before=observe(browser)
            assert before["board"]==position.board and not before["disabled"]
            selector="#btn-pass" if move is None else f'#go-hits .hit[data-i="{move}"]'
            checked(browser,"browser_click",{"target":selector})
            position.play(move)
            # Page schedules its advance after 250/300ms, including two-pass endings.
            time.sleep(.35)
            state=settled(browser)
            (output/"last-observation.json").write_text(json.dumps(state,indent=2),encoding="utf-8")
            events=state["events"][len(before["events"]):]
            assert any(e["trusted"] and (e["pass"] if move is None else e["index"]==str(move)) for e in events)
            infer_reply(position,state)
            actions.append({"turn":turn,"model_move":coord(move,args.size),"index":move,
                "decision_seconds":elapsed,"events":events,"ply_after":position.ply,"board_after":state["board"]})
            (output/"moves.json").write_text(json.dumps(actions,indent=2),encoding="utf-8")
            (output/"position.json").write_text(json.dumps({"page":state,"history":position.history},indent=2),encoding="utf-8")
            print(f"Go {turn}: {coord(move,args.size)}; {position.ply} plies; {state['status']}",flush=True)
        duration=time.monotonic()-started
        assert position.game_over and terminal(state), "Turn limit is not a completed Go game"
        score=position.score()
        numbers=[float(x) for x in re.findall(r"\d+(?:\.\d+)?",state["status"])]
        assert numbers==[score["margin"],max(score["black"],score["white"]),min(score["black"],score["white"])], (numbers,score)
        assert state["status"].startswith("You win" if score["winner"]==1 else "The AI wins")
        checked(browser,"browser_take_screenshot",{"filename":"final.png","scale":"css"})
        (output/"game.sgf").write_text(position.to_sgf(),encoding="utf-8")
        report={"verified":True,"result":score["result"],"score":score,"size":args.size,
            "reason":"two consecutive passes and area scoring","plies":position.ply,
            "model_moves":len(actions),"trusted_clicks":len(actions),"model":MODEL,
            "opponent":"LK Forge medium MCTS","url":URL,"local_inference":model.base_url,
            "elapsed_seconds":round(duration,3),"median_model_seconds":round(statistics.median(latencies),3),
            "time_control":"untimed fast decisions","after_chess":str(args.after_chess.resolve()),
            "utc":datetime.now(timezone.utc).isoformat()}
        (output/"verification.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        print(json.dumps(report),flush=True)
    return 0


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
