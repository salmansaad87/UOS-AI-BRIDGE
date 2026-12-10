from pathlib import Path
import base64, http.client, json, os, tempfile, threading, unittest
from cryptography.fernet import Fernet
import server as app

class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        os.environ['DUO_DATA_KEY']=Fernet.generate_key().decode()
        app.DB=cls.tmp.name+'/test.sqlite'
        app.schema()
        cls.first='a'*43;cls.second='b'*43;cls.other='c'*43
        with app.db() as c:
            c.executemany('insert into tokens values (?,?)',[(app.tokenhash(cls.first),'owner'),(app.tokenhash(cls.second),'owner'),(app.tokenhash(cls.other),'other')])
        cls.server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.thread.join();cls.server.server_close();cls.tmp.cleanup()
    def request(self,method,path,token=None,data=None):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=4)
        headers={'Content-Type':'application/json'}
        if token:headers['Authorization']='Bearer '+token
        try:
            c.request(method,path,json.dumps(data).encode() if data is not None else None,headers)
            r=c.getresponse()
            return r.status,json.loads(r.read())
        finally:c.close()
    def test_catalog_auth(self):
        self.assertEqual(self.request('GET','/v1/identities')[0],401)
        status,body=self.request('GET','/v1/identities',self.first)
        self.assertEqual(status,200)
        self.assertEqual({x['id'] for x in body['identities']},{'magnafisa_identity','lumina_identity'})
    def test_isolation_and_conflict(self):
        route='/v1/memory'
        base=self.request('GET',route,self.first)[1]['revision']
        content='private demo note only'
        code,v=self.request('PUT',route,self.first,{'text':content,'base_revision':base})
        self.assertEqual((code,v['revision']),(200,base+1))
        self.assertEqual(self.request('GET',route,self.second)[1]['text'],content)
        self.assertEqual(self.request('GET',route,self.other)[1]['text'],'')
        self.assertEqual(self.request('PUT',route,self.second,{'text':'stale','base_revision':base}),(409,v))
        self.assertNotIn(content.encode(),Path(app.DB).read_bytes())
    def test_live_vision_mock(self):
        self.request('PUT','/v1/memory',self.first,{'text':'opt-in test only','base_revision':self.request('GET','/v1/memory',self.first)[1]['revision']})
        route='/v1/chat/magnafisa_identity'
        seen=[]
        original=app.generate
        app.generate=lambda m,i,n,p:(seen.append((m,i,n,p)) or 'mock reply')
        try:
            self.assertEqual(self.request('POST',route,self.first,{'message':'See?','snapshot':'invalid attachment'})[0],400)
            image=base64.b64encode(b'\xff\xd8\xff'+b'snapshot test bytes'+b'\xff\xd9').decode()
            code,out=self.request('POST',route,self.first,{'message':'Describe it','snapshot':image,'include_notebook':True})
            self.assertEqual((code,out['reply']),(200,'mock reply'))
            self.assertEqual(seen[0][2:],('opt-in test only',image))
            self.assertEqual(self.request('GET',route,self.second)[1]['messages'][-1]['content'],'mock reply')
            self.assertEqual(self.request('GET',route,self.other)[1]['messages'],[])
            self.assertNotIn(image,str(out))
        finally:app.generate=original
    def test_provider_payload_no_live_call(self):
        import io
        from unittest.mock import patch
        output={'output':[{'type':'message','content':[{'type':'output_text','text':'fixture'}]}]}
        def mocked(request,timeout):
            p=json.loads(request.data)
            self.assertFalse(p['store'])
            self.assertEqual(p['input'][-1]['content'][1]['type'],'input_image')
            return io.BytesIO(json.dumps(output).encode())
        with patch.dict(os.environ,{'OPENAI_API_KEY':'synthetic-test-key','DUO_MODEL':'fixture'}),patch.object(app.urllib.request,'urlopen',mocked):
            self.assertEqual(app.generate([{'role':'user','content':'Describe'}],'Lumina',None,'ZmFrZQ=='),'fixture')
if __name__=='__main__': unittest.main(verbosity=2)
