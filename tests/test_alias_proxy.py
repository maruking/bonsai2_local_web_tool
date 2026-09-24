import json,urllib.request,urllib.error
root='http://127.0.0.1:80'
with urllib.request.urlopen(urllib.request.Request(root+'/api/status',headers={'Host':'bonsai_local.net'})) as response:
    status=json.load(response);assert response.status==200 and status['bonsai']=='OFF'
request=urllib.request.Request(root+'/api/characters',data=json.dumps({'action':'list'}).encode(),
    headers={'Host':'bonsai_local.net','Origin':'http://bonsai_local.net','Content-Type':'application/json'})
with urllib.request.urlopen(request) as response:
    assert response.status==200 and isinstance(json.load(response)['characters'],list)
for headers in ({'Host':'evil.net'},{'Host':'bonsai_local.net','Origin':'http://evil.net'}):
    try:urllib.request.urlopen(urllib.request.Request(root+'/api/status',headers=headers));raise AssertionError('Origin/Host accepted')
    except urllib.error.HTTPError as error:assert error.code==403
print('LOCAL ALIAS PROXY TEST PASSED: GET, POST, Host/Origin guards, Bonsai OFF')
