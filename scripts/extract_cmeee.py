import zipfile, os
path = 'C:/Users/20136/Documents/Codex/medical-imaging-second-brain/external_datasets/CMeEE-V2'
os.makedirs(path, exist_ok=True)
with zipfile.ZipFile('C:/Users/20136/Downloads/CMeEE-V2.zip', 'r') as z:
    for info in z.infolist():
        if not info.filename.endswith('/'):
            clean = info.filename.encode('cp437').decode('utf-8') if any(b > 127 for b in info.filename.encode('cp437', errors='replace')) else info.filename
            out = os.path.join(path, os.path.basename(clean))
            with open(out, 'wb') as f:
                f.write(z.read(info))
            print(f'Extracted: {clean}')