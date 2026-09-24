"""CPU-only resize/crop/encode/ZIP subprocess. No queue or runtime ownership."""
import json,sys,zipfile
from pathlib import Path
from PIL import Image
import image_tools
request=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
if request.get('zip'):
    with zipfile.ZipFile(request['output'],'w',zipfile.ZIP_DEFLATED) as archive:
        for path in request['files']:archive.write(path,Path(path).name)
    print('{}')
else:
    body=request['body']
    with Image.open(request['input']) as opened:im=opened.convert('RGBA')
    if request.get('target_size'):im=im.resize(tuple(request['target_size']),Image.Resampling.LANCZOS)
    elif body['operation'] not in ('upscale','background'):im=image_tools.cpu(im,body)
    image_tools.encode(im,Path(request['output']),request['format'],int(body.get('quality',90)),body.get('background','#ffffff'))
    print(json.dumps({'output_resolution':list(im.size),'backend':'pillow-cpu'}))
