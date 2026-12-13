"""Uvicorn worker with a private stdin lifecycle channel owned by local administration."""
import argparse
import sys
import json
import time
from pathlib import Path
import threading
import uvicorn

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--host',required=True)
    parser.add_argument('--port',required=True,type=int)
    parser.add_argument('--stop-file',type=Path)
    parser.add_argument('--token')
    parser.add_argument('--ssl-certfile')
    parser.add_argument('--ssl-keyfile')
    args=parser.parse_args()
    if bool(args.stop_file)!=bool(args.token):parser.error('Canal de parada incompleto')
    server=uvicorn.Server(uvicorn.Config('app:app',host=args.host,port=args.port,timeout_graceful_shutdown=30,ssl_certfile=args.ssl_certfile,ssl_keyfile=args.ssl_keyfile))
    def listen():
        if args.stop_file:
            while not server.should_exit:
                try:
                    d=json.loads(args.stop_file.read_text(encoding='utf-8'))
                    if isinstance(d,dict) and d.get('token')==args.token:break
                except (OSError,ValueError):pass
                time.sleep(.25)
        else:
            # EOF also requests shutdown if the local manager disappears.
            for line in sys.stdin:
                if line.strip()=='STOP':break
        server.should_exit=True
    threading.Thread(target=listen,daemon=True,name='erp360-stop-channel').start()
    server.run()
    return 0 if server.started or server.should_exit else 1

if __name__=='__main__':raise SystemExit(main())
