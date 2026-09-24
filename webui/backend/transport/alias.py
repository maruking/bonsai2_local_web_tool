"""Loopback alias transport, without domain dependencies."""
import http.server
import http.client
import time
from backend.core.config import PROJECT

class AliasProxy(http.server.BaseHTTPRequestHandler):
    """Loopback-only port 80 bridge for bonsai_local.net; no public interface."""
    def log_message(self, fmt, *args):
        with (PROJECT/'data/alias-proxy.log').open('a',encoding='utf-8') as stream:
            stream.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {self.client_address[0]} {fmt % args}\n')
    def relay(self):
        if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','') not in ('bonsai_local.net','bonsai_local.net:80'):
            self.send_error(403,'Loopback alias required');return
        origin=self.headers.get('Origin')
        if origin and origin not in ('http://bonsai_local.net','http://bonsai_local.net:80'):
            self.send_error(403,'Origin not allowed');return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<=length<=35_000_000:
                self.send_error(413);return
            data=self.rfile.read(length) if length else None
            skipped={'host','origin','connection','proxy-connection','transfer-encoding','content-length'}
            headers={k:v for k,v in self.headers.items() if k.lower() not in skipped}
            headers['Host']='127.0.0.1:8765'
            if origin:headers['Origin']='http://127.0.0.1:8765'
            if data is not None:headers['Content-Length']=str(length)
            con=http.client.HTTPConnection('127.0.0.1',8765,timeout=210)
            try:
                con.request(self.command,self.path,body=data,headers=headers)
                response=con.getresponse();self.send_response(response.status)
                for key,value in response.getheaders():
                    if key.lower() not in ('connection','transfer-encoding','server','date'):
                        self.send_header(key,value)
                self.end_headers()
                while True:
                    chunk=response.read(256*1024)
                    if not chunk:break
                    self.wfile.write(chunk)
            finally:con.close()
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as exc:self.send_error(502,str(exc))
    do_GET=relay
    do_POST=relay
