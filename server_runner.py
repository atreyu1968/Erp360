"""Uvicorn worker with a private stdin lifecycle channel owned by local administration."""
import argparse
import sys
import threading
import uvicorn

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--host',required=True)
    parser.add_argument('--port',required=True,type=int)
    args=parser.parse_args()
    server=uvicorn.Server(uvicorn.Config('app:app',host=args.host,port=args.port,timeout_graceful_shutdown=30))
    def listen():
        # EOF also requests shutdown if the local manager disappears.
        for line in sys.stdin:
            if line.strip()=='STOP':break
        server.should_exit=True
    threading.Thread(target=listen,daemon=True,name='erp360-stop-channel').start()
    server.run()
    return 0 if server.started or server.should_exit else 1

if __name__=='__main__':raise SystemExit(main())
