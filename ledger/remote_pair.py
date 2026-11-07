"""Display this device's controller pairing code only in the user's terminal."""
from pathlib import Path
import json
from .remote_protocol import encode,read_config

def main():
    config=read_config(Path.home()/'.ledger/remote/config.dpapi')
    code=encode(json.dumps({'url':config['url'],'token':config['control_token'],'key':config['key']},separators=(',',':')).encode())
    print('LEDGER REMOTE — PRIVATE DEVICE PAIRING\n')
    print('Open '+config['url']+' on your phone or browser.')
    print('Paste this connection code into Pair device:\n')
    print(code)
    print('\nThis code grants control of this desktop. Keep it private.')
    input('After pairing, press Enter to close this window.')

if __name__=='__main__':main()
