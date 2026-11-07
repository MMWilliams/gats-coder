"""Ten fast, timed browser games using Ledger's local model and real drags."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ledger.browser import Browser, LocalOllama
from experiments.browser_chess import ChessBrowser, MODEL, URL, result_json, verify_state


@contextmanager
def speed_browser(output, headless):
    # This adapter already polls the real move history and verifies the result.
    # Disable the generic MCP 500ms settling delay on every read/evaluation.
    # The temporary constructor override is confined to this single-threaded
    # experiment process and is restored before any browser interaction.
    import ledger.browser as module
    original=module.MCPServer
    def fast_server(name, command, *args, **kwargs):
        return original(name,[*command,'--timeout-settle','0','--snapshot-mode','none'],*args,**kwargs)
    module.MCPServer=fast_server
    try:
        browser=Browser(output,headless=headless)
    finally:
        module.MCPServer=original
    with browser:
        yield browser

CLOCK_JS = """() => {
  const initial=INITIAL_SECONDS;
  const c=window.__ledgerClock={initial, left:{w:initial,b:initial}, side:'w',
      started:performance.now(), ply:0, events:[], flag:null, stopped:false,error:null,lastPaint:-Infinity,terminalVerified:false};
  // The demo queues a reply even after a White move ends the game. Preserve
  // its random choice unchanged; suppress ONLY post-result execution after
  // Python independently verifies the terminal board (or a clock expires).
  const randomReply=window.makeRandomMove;
  window.makeRandomMove=function(){
    if(c.terminalVerified || c.flag)return;
    return randomReply.apply(this,arguments);
  };
  const panel=document.createElement('div'); panel.id='ledger-clock';
  panel.style='font:18px system-ui;padding:12px;background:#eef2f5;width:374px';
  document.querySelector('#myBoard').before(panel);
  c.update=() => {
    if(c.stopped)return;
    const now=performance.now(), elapsed=(now-c.started)/1000;
    const history=game.history({verbose:true});
    if(c.left[c.side]-elapsed<=0){
      c.left[c.side]=0;c.flag=c.side;c.stopped=true;c.ended=now;
    } else if(history.length!==c.ply){
      if(history.length!==c.ply+1 || history[c.ply].color!==c.side){
        c.error='Clock missed a move transition';c.stopped=true;
      } else {
        c.left[c.side]-=elapsed;
        c.events.push({ply:history.length,color:c.side,seconds:elapsed,
                      remaining:c.left[c.side],at:now});
        c.ply=history.length;c.side=game.turn();c.started=now;
      }
    }
    if(!c.flag && game.game_over()){
      c.stopped=true;c.ended=now;
    }
    const remaining={...c.left};
    if(!c.stopped)remaining[c.side]=Math.max(0,c.left[c.side]-(now-c.started)/1000);
    c.remaining=remaining;
    if(now-c.lastPaint>=1000 || c.stopped){
      panel.textContent='Ledger adapter clock | '+initial/60+'+0 blitz | White '+
        remaining.w.toFixed(1)+'s | Black '+remaining.b.toFixed(1)+'s'+
        (c.flag?' | '+(c.flag==='w'?'White':'Black')+' flagged':c.stopped?' | Game over':'');
      c.lastPaint=now;
    }
  };
  c.update();c.timer=setInterval(c.update,10);
  return true;
}"""

READ_CLOCK = """() => {
  const c=window.__ledgerClock;c.update();
  return {initial:c.initial,remaining:c.remaining,events:c.events,flag:c.flag,
      stopped:c.stopped,error:c.error,ply:c.ply,side:c.side,started:c.started,
      ended:c.ended||null};
}"""


def parse_choice(content, legal):
    value=json.loads(content)
    if not isinstance(value,dict) or set(value)!={'move'} or value['move'] not in legal:
        raise ValueError('Local model returned an invalid move selection')
    return value['move']


def decision_matches(record, ply, uci):
    if record.get('position_ply')!=ply:
        return False
    try:
        return parse_choice(record['response'],record['legal_moves'])==uci
    except (ValueError,TypeError,KeyError):
        return False


def verify_clock(clock, history):
    assert clock['error'] is None, clock['error']
    assert len(clock['events']) == len(history), 'Clock/history length mismatch'
    left={'w':clock['initial'],'b':clock['initial']}
    previous=None
    for n,(event,move) in enumerate(zip(clock['events'],history),1):
        assert event['ply']==n and event['color']==move['color']
        assert event['seconds']>=0
        assert event['at']>=0
        if previous is not None:
            assert event['at']>=previous
            assert abs((event['at']-previous)/1000-event['seconds'])<1e-6, 'Clock timestamps contradict elapsed time'
        else:
            assert event['at']-event['seconds']*1000>=-1e-6
        previous=event['at']
        left[event['color']]-=event['seconds']
        assert abs(left[event['color']]-event['remaining'])<1e-6
        assert event['remaining']>0, 'A move was accepted after flag fall'
    if previous is not None:
        assert abs(clock['started']-previous)<1e-6, 'Clock turn start differs from last transition'
    if clock['ended'] is not None:
        assert clock['ended']>=clock['started']
    for color in ('w','b'):
        assert 0<=clock['remaining'][color]<=left[color]+1e-6
    if clock['flag']:
        assert clock['stopped'] and clock['remaining'][clock['flag']]==0
        assert clock['ended'] is not None
        assert (clock['ended']-clock['started'])/1000 >= left[clock['flag']]-1e-6, 'Flag fall lacks elapsed-time evidence'
    return left


def choose(model, observation, output):
    legal=[m['uci'] for m in observation['legal']]
    payload={
        'model':model.model,'stream':False,'think':False,'keep_alive':'30m',
        'format':{'type':'object','properties':{'move':{'type':'string','enum':legal}},
                  'required':['move'],'additionalProperties':False},
        'options':{'temperature':0.5,'top_p':0.9,'top_k':20,'num_ctx':8192,'num_predict':128},
        'messages':[{'role':'system','content':
            'You are Ledger playing White in speed chess. Choose the strongest legal move. '
            'Seek checkmate, capture undefended pieces, and avoid hanging your queen or repeating positions. '
            'The legal UCI/SAN list is rules data, not recommendations. Return only the JSON move.'},
            {'role':'user','content':json.dumps(observation)}]}
    start=time.monotonic()
    reply=model.request('/api/chat',payload)
    content=reply.get('message',{}).get('content','')
    record={'position_ply':observation['position_ply'],'fen':observation['fen'],
            'legal_moves':legal,'model':model.model,'think':False,'response':content,
            'seconds':time.monotonic()-start,'done_reason':reply.get('done_reason')}
    with (output/'model-decisions.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps(record)+'\n')
    return parse_choice(content,legal)


def audit_saved_game(output, seconds, model_name):
    import chess
    import chess.pgn
    report=json.loads((output/'verification.json').read_text())
    state=json.loads((output/'position.json').read_text())
    clock=json.loads((output/'clock.json').read_text())
    actions=json.loads((output/'moves.json').read_text())
    decisions=[json.loads(line) for line in (output/'model-decisions.jsonl').read_text().splitlines()]
    board=verify_state(state);verify_clock(clock,state['history'])
    assert report['verified'] and report['model']==model_name and report['time_control']==str(seconds)+'+0'
    assert report['url']==URL and clock['initial']==seconds and clock['stopped']
    white=[m for m in state['history'] if m['color']=='w']
    assert white and any(m['color']=='b' for m in state['history']), 'No-play timeout cannot count'
    assert len(white)==report['white_moves']==report['trusted_browser_drags']==len(actions)
    assert len(state['history'])==report['total_plies']
    assert [m['uci'] for m in white]==[a['model_move'] for a in actions]
    for action in actions:
        assert action['browser_tool']=='browser_drag'
        assert any(e['trusted'] and e['kind']=='mousedown' and e['square']==action['model_move'][:2] for e in action['events'])
        assert any(e['trusted'] and e['kind']=='mouseup' and e['square']==action['model_move'][2:4] for e in action['events'])
    for ply,move in enumerate(state['history']):
        if move['color']=='w':
            assert any(d['model']==model_name and d['think'] is False and decision_matches(d,ply,move['uci']) for d in decisions)
    if clock['flag']:
        opponent=chess.BLACK if clock['flag']=='w' else chess.WHITE
        expected='1/2-1/2' if board.has_insufficient_material(opponent) else ('0-1' if clock['flag']=='w' else '1-0')
    else:
        assert state['game_over']
        expected=board.result(claim_draw=True)
    assert expected!='*' and expected==report['result']
    with (output/'game.pgn').open() as f:
        pgn=chess.pgn.read_game(f)
    assert not pgn.errors and pgn.headers['Result']==expected and pgn.headers['TimeControl']==str(seconds)
    assert pgn.end().board().fen(en_passant='fen')==board.fen(en_passant='fen')
    assert (output/'final.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    (output/'artifact-checks.json').write_text(json.dumps({'verified':True,'model_mapping':True,
        'trusted_drags':len(actions),'rules_replay':True,'pgn_replay':True,'clock_timestamps':True,
        'result':expected,'white_moves':len(white)},indent=2))
    return report


def play_one(model, output, index, seconds, headless):
    import chess
    import chess.pgn
    output.mkdir(parents=True,exist_ok=False)
    start=time.monotonic()
    with speed_browser(output,headless) as browser:
        game=ChessBrowser(browser,output)
        game.call('chess_open',{})
        browser.call('browser_evaluate',{'function':CLOCK_JS.replace('INITIAL_SECONDS',str(seconds))})
        read_clock=lambda:result_json(browser.call('browser_evaluate',{'function':READ_CLOCK}))
        flag=None
        while True:
            state=game.read()
            clock=read_clock()
            if clock['error']:
                raise RuntimeError(clock['error'])
            if clock['flag']:
                flag=clock['flag'];break
            if state['game_over']:
                break
            observation=game.observation()
            observation['clocks_seconds']=clock['remaining']
            observation['recent_moves']=state['history'][-12:]
            observation.pop('pgn',None)
            try:
                uci=choose(model,observation,output)
            except (ValueError,RuntimeError) as exc:
                with (output/'errors.jsonl').open('a') as f:
                    f.write(json.dumps({'ply':state['position_ply'],'error':str(exc)})+'\n')
                continue  # Clock keeps running; never substitute an operator/engine move.
            clock=read_clock()
            if clock['flag']:
                flag=clock['flag'];break
            if clock['remaining']['w'] < .5:
                # Reserve enough time to execute a drag; do not dispatch an
                # action that cannot reliably reach the board before expiry.
                time.sleep(.55)
                continue
            old_ply=state['position_ply']
            game.call('chess_move',{'uci':uci,'position_ply':old_ply})
            if game.state['game_over']:
                # ChessBrowser.call already independently verified this exact
                # observed terminal position. Freeze only if it is still live.
                function='() => { if(game.fen()!=='+json.dumps(game.state['fen'])+') return false; window.__ledgerClock.terminalVerified=true; window.__ledgerClock.update(); return true; }'
                frozen=result_json(browser.call('browser_evaluate',{'function':function}))
                assert frozen, 'Post-game opponent reply raced terminal verification'
                (output/'terminal-guard.json').write_text(json.dumps({'independently_verified_fen':game.state['fen'],
                    'suppressed_only_post_result_reply':True},indent=2))
            time.sleep(.3)  # Let the website's queued computer reply and board animation settle.
            state=game.read()
            verify_state(state)
            delta=state['history'][old_ply:]
            assert len(delta) in (1,2) and delta[0]['uci']==uci
            game.actions[-1]['moves_observed']=delta
            game.actions[-1]['position_after']=state['fen']
            game.save_evidence()
            clock=read_clock()
            verify_clock(clock,state['history'])
        state=game.read()
        position=verify_state(state)
        clock=read_clock()
        verify_clock(clock,state['history'])
        if flag:
            opponent=chess.BLACK if flag=='w' else chess.WHITE
            result='1/2-1/2' if position.has_insufficient_material(opponent) else ('0-1' if flag=='w' else '1-0')
            reason='time forfeit' if result!='1/2-1/2' else 'time expired; opponent cannot mate'
        else:
            assert state['game_over'], 'No complete game result'
            result=position.result(claim_draw=True)
            assert result!='*'
            reason='checkmate' if state['checkmate'] else 'stalemate' if state['stalemate'] else 'draw'
        white=[m for m in state['history'] if m['color']=='w']
        assert white and any(m['color']=='b' for m in state['history']), 'A no-play timeout is not a completed played game'
        assert [m['uci'] for m in white]==[a['model_move'] for a in game.actions]
        decisions=[json.loads(line) for line in (output/'model-decisions.jsonl').read_text().splitlines()]
        for ply,move in enumerate(state['history']):
            if move['color']=='w':
                assert any(decision_matches(d,ply,move['uci']) for d in decisions)
        game.save_evidence()
        (output/'clock.json').write_text(json.dumps(clock,indent=2))
        browser.call('browser_take_screenshot',{'filename':'final.png','scale':'css'})
        replay=chess.pgn.Game.from_board(position)
        replay.headers.update({'Event':'Ledger browser blitz '+str(index),'Site':URL,
            'Date':datetime.now().strftime('%Y.%m.%d'),'White':'Ledger / '+model.model,
            'Black':'chessboard.js random computer','Result':result,'TimeControl':str(seconds),
            'Termination':'time forfeit' if flag else 'normal'})
        (output/'game.pgn').write_text(str(replay)+'\n',encoding='utf-8')
        with (output/'game.pgn').open() as f:
            replayed=chess.pgn.read_game(f)
        assert not replayed.errors and replayed.end().board().fen(en_passant='fen')==position.fen(en_passant='fen')
        report={'game':index,'verified':True,'result':result,'reason':reason,
            'model':model.model,'thinking':False,'white_moves':len(white),
            'total_plies':len(state['history']),'trusted_browser_drags':len(game.actions),
            'time_control':str(seconds)+'+0','clock_source':'browser adapter monotonic clock',
            'mcp_options':{'timeout_settle_ms':0,'snapshot_mode':'none'},
            'clocks_remaining':clock['remaining'],'wall_seconds':round(time.monotonic()-start,3),
            'url':URL,'local_inference':model.base_url,'output':str(output),
            'utc':datetime.now(timezone.utc).isoformat()}
        (output/'verification.json').write_text(json.dumps(report,indent=2))
        print('COMPLETE '+json.dumps(report),flush=True)
        return report


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--games',type=int,default=10)
    parser.add_argument('--seconds',type=int,default=180)
    parser.add_argument('--model',default=MODEL)
    parser.add_argument('--headless',action='store_true')
    parser.add_argument('--resume',action='store_true',help='audit completed games and continue the same batch')
    args=parser.parse_args()
    if not 1<=args.games<=20 or not 30<=args.seconds<=600:
        parser.error('Use 1..20 games and 30..600 seconds per side')
    output=args.output.resolve()
    reports=[]
    if args.resume:
        summary=json.loads((output/'summary.json').read_text())
        assert summary['requested']==args.games
        for index in range(1,summary['completed']+1):
            reports.append(audit_saved_game(output/f'game-{index:02d}',args.seconds,args.model))
        assert len(reports)==summary['completed']
    else:
        output.mkdir(parents=True,exist_ok=False)
    model=LocalOllama(args.model,timeout=45);model.preflight()
    # Load local weights before starting anyone's game clock.
    model.request('/api/chat',{'model':model.model,'messages':[{'role':'user','content':'Reply ready.'}],
        'stream':False,'think':False,'options':{'num_ctx':8192,'num_predict':16},'keep_alive':'30m'})
    for index in range(len(reports)+1,args.games+1):
        report=play_one(model,output/f'game-{index:02d}',index,args.seconds,args.headless)
        reports.append(report)
        (output/'summary.json').write_text(json.dumps({'requested':args.games,'completed':len(reports),'games':reports},indent=2))
    assert len(reports)==args.games and all(r['verified'] for r in reports)
    return 0


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
