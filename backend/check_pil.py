from pathlib import Path
p = Path(r"C:\Users\Userabcd\AppData\Local\Programs\Python\Python313\Lib\site-packages\PIL\Image.py")
print('exists', p.exists())
data = p.read_bytes()
print('size', len(data))
print('nulls', data.count(b'\x00'))
print(data[:200])
