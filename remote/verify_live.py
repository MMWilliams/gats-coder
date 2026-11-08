"""Live encrypted remote acceptance. Never prints pairing material or screenshots.

--browser approves only navigation to the script's own harmless loopback fixture.
"""
from pathlib import Path
import argparse
import base64
import io
import json
import secrets
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ledger.remote_agent import Relay
from ledger.remote_protocol import read_config,decode,seal,unseal

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--browser',action='store_true')
    args=parser.parse_args()
    config=read_config(Path.home()/'.ledger/remote/config.dpapi')
    relay=Relay(config['url'],config['control_token']);key=decode(config['key'])
    def send(command):
        identity=str(uuid.uuid4());relay.call('/api/commands',{'id':identity,'payload':seal(key,identity,command)})
        return identity
    status=relay.call('/api/status')
    if not status['agent_online']:raise RuntimeError('Local worker is offline')
    command={'type':'observe'};server=None;hits=[]
    marker='Ledger verification '+secrets.token_hex(6)
    if args.browser:
        class Fixture(BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path);body=('<!doctype html><title>Ledger fixture</title><h1>'+marker+'</h1>').encode()
                self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(body)
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Fixture)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{server.server_port}/'
        command={'type':'task','mode':'browser','text':f'Open {url} and report the exact visible heading. Finish after reading it. Do not interact with any forms.'}
    identity=send(command);cursor=0;approved=set();shot=False;reported=False;state=None
    try:
        deadline=time.monotonic()+180
        while time.monotonic()<deadline:
            response=relay.call('/api/events?after='+str(cursor));cursor=response['cursor']
            for event in response['events']:
                if event['id']!=identity:continue
                value=unseal(key,event['event_id'],event['payload'])
                if value.get('type')=='approval' and value['approval_id'] not in approved:
                    approved.add(value['approval_id']);action=value.get('action');params=value.get('arguments',{})
                    allowed=bool(args.browser and action=='browser_navigate' and params.get('url')==url)
                    send({'type':'approval','approval_id':value['approval_id'],'allow':allowed})
                    print('Fixture approval:',action,'allowed' if allowed else 'denied',flush=True)
                if value.get('type')=='screenshot':
                    from PIL import Image
                    data=base64.b64decode(value['data'].split(',',1)[1])
                    with Image.open(io.BytesIO(data)) as image:
                        image.verify();shot=True
                if value.get('type')=='message' and value.get('role')=='assistant':
                    reported=marker in value.get('text','')
                if value.get('type')=='error':print('Worker error:',value.get('reason',value.get('text','runtime error')),flush=True)
                if value.get('type')=='task':state=value['state'];print('Task state:',state,flush=True)
            if state in {'completed','paused','failed','cancelled'}:
                if args.browser:
                    if not (state=='completed' and hits and reported):
                        raise RuntimeError(f'Browser acceptance failed: state={state}, observed fixture={bool(hits)}, exact heading report={reported}')
                elif not (state=='completed' and shot):raise RuntimeError('Real desktop screenshot was not verified')
                print(json.dumps({'verified':True,'kind':'browser-local-model' if args.browser else 'desktop-observe',
                    'screenshot_decoded':shot,'fixture_observed':bool(hits),'exact_heading_report':reported,
                    'model':config['model'],'task_id':identity}),flush=True)
                return
            time.sleep(1)
        send({'type':'cancel','task_id':identity});raise RuntimeError('Live acceptance timed out; cancellation requested')
    finally:
        if server:server.shutdown();server.server_close()

if __name__=='__main__':main()
