"""Read a pinned object on PyPI. No redirects, no automatic retries."""
import http.client, time, urllib.parse, re
from q5 import sha, must
class Remote:
    def __init__(self,t):
        u=urllib.parse.urlsplit(t['url'])
        must(u.scheme=='https' and u.netloc=='files.pythonhosted.org' and re.fullmatch(r'/packages/[\w./+-]+\.whl',u.path) and not u.query and not u.fragment,'非固定 PyPI 地址')
        self.obj=u.path
        self.n=t['size']
        self.client=http.client.HTTPSConnection('files.pythonhosted.org',timeout=35)
        self.hist=[]
    def get(self,l,r):
        c=self.client
        a=time.monotonic();want=f'bytes {l}-{r-1}/{self.n}'
        c.request('GET',self.obj,headers={'Range':f'bytes={l}-{r-1}','Accept-Encoding':'identity','User-Agent':'BridgeRange-Q8/1.0'})
        resp=c.getresponse()
        try:
            out={'l':l,'r':r,'status':resp.status,'range':resp.getheader('Content-Range'),'date':resp.getheader('Date'),'etag':resp.getheader('ETag')}
            self.hist.append(out)
            must(resp.status==206 and out['range']==want and resp.getheader('Content-Encoding','identity')=='identity','服务器未按指定区间响应')
            must(resp.getheader('Content-Length',str(r-l))==str(r-l),'声明长度不同')
            b=resp.read(r-l+1)
            must(len(b)==r-l,'响应长度错误')
            out.update(sha=sha(b),sec=round(time.monotonic()-a,4))
            return b
        finally:resp.close()
    def close(self):self.client.close()