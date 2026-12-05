"""Regression fixture for a queued computer reply after a verified draw.

Reconstructs a previously observed game as test setup. This is not a played
model game and must never be included in the ten-game completion count.
"""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from experiments.browser_chess import ChessBrowser, result_json, verify_state
from experiments.browser_speed_chess import CLOCK_JS, speed_browser


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--record',required=True,type=Path)
    args=parser.parse_args()
    source=json.loads(args.record.read_text())
    expected=verify_state(source)
    assert source['game_over'] and expected.is_repetition(3)
    prefix=source['history'][:-1];last=source['history'][-1]
    assert last['color']=='w'
    for freeze in (False,True):
        with tempfile.TemporaryDirectory(prefix='ledger-chess-terminal-test-') as directory:
            with speed_browser(Path(directory),True) as browser:
                adapter=ChessBrowser(browser,Path(directory));adapter.call('chess_open',{})
                setup='() => {game.reset(); for(const san of '+json.dumps([m['san'] for m in prefix])+') game.move(san); board.position(game.fen(),false); return true;}'
                browser.call('browser_evaluate',{'function':setup})
                browser.call('browser_evaluate',{'function':CLOCK_JS.replace('INITIAL_SECONDS','180').replace('ply:0,',f'ply:{len(prefix)},')})
                adapter.call('chess_move',{'uci':last['uci'],'position_ply':len(prefix)})
                terminal=adapter.state
                assert terminal['fen']==source['fen']
                verify_state(terminal)
                if freeze:
                    function='() => { if(game.fen()!=='+json.dumps(terminal['fen'])+') return false; window.__ledgerClock.terminalVerified=true; window.__ledgerClock.update(); return true; }'
                    assert result_json(browser.call('browser_evaluate',{'function':function}))
                time.sleep(.45)
                after=adapter.read()
                if freeze:
                    assert after['fen']==terminal['fen'] and after['history']==terminal['history']
                    verify_state(after)
                else:
                    assert len(after['history'])==len(terminal['history'])+1
                    assert after['fen']!=terminal['fen']
                print('PASS: '+('verified draw preserved' if freeze else 'unfixed post-game reply reproduced'),flush=True)


if __name__=='__main__':
    main()
