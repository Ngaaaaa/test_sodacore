import urllib.request
import urllib.error

url = 'http://127.0.0.1:1234/api/v1/models'
req = urllib.request.Request(url, headers={'Accept': 'application/json'})
try:
    with urllib.request.urlopen(req, timeout=10) as r:
        print('STATUS', r.getcode())
        print(r.read().decode())
except Exception as e:
    print(type(e).__name__, e)