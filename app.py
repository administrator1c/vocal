import os, sys, time, uuid, shutil, subprocess, threading, zipfile, json, logging
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, request, jsonify, render_template, send_from_directory, abort
from werkzeug.exceptions import RequestEntityTooLarge

app=Flask(__name__)
app.config['MAX_CONTENT_LENGTH']=52*1024*1024
ROOT=Path(os.environ.get('JOB_DIR','/tmp/lunaris-jobs')).resolve(); ROOT.mkdir(parents=True,exist_ok=True)
MODE=os.getenv('STEM_MODE','ai'); MAX_SECONDS=int(os.getenv('MAX_SECONDS','420' if MODE=='lite' else '180')); TTL=3600
PASSWORD=os.getenv('APP_PASSWORD',''); JOBS={}; LOCK=threading.Lock(); POOL=ThreadPoolExecutor(max_workers=1)
EXTS={'.mp3','.wav','.flac','.m4a','.aac','.ogg','.oga','.mp4','.aiff','.aif','.webm','.mov','.m4v','.caf','.opus','.alac','.wma','.amr','.3gp','.mkv','.avi','.mpeg','.mpg','.m4b'}
LABELS={'vocals':'Vocal','instrumental':'Instrumental','drums':'Drum','bass':'Bass','piano':'Piano','guitar':'Guitar','other':'Other','kick':'Kick','snare':'Snare','cymbals':'Cymbals','toms':'Toms','hihat':'Hi-hat','clap':'Clap','melody':'Melody','pluck':'Pluck'}

def run(args,timeout=1200):
    p=subprocess.run([str(a) for a in args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,text=True)
    if p.returncode: raise RuntimeError(p.stderr[-2500:] or 'Audio processing failed')
    return p.stdout

def ff(inp,out,af=None):
    args=['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y','-i',inp,'-vn','-map','0:a:0','-t',str(MAX_SECONDS),'-ac','2','-ar','44100']
    if af: args+=['-af',af]
    run(args+['-c:a','pcm_s16le',out],180)

def update(j,**kw):
    with LOCK: JOBS[j].update(kw)

def demucs(inp,out,model,repo=None):
    args=[sys.executable,'-m','demucs.separate','-n',model,'-d','cpu','--shifts','0','--overlap','0.15','--segment','4','-j','1','--clip-mode','clamp','-o',out]
    if repo: args+=['--repo',repo]
    run(args+[inp],1800)
    return out/model/inp.stem

def process(j,src):
    folder=ROOT/j; out=folder/'stems'; out.mkdir(); kinds={}; warnings=[]
    def put(name,source=None,filter=None,kind='AI'):
        target=out/(name+'.wav'); ff(source,target,filter); kinds[name]=kind
    try:
        update(j,status='running',progress=8,message='Kiểm tra và chuẩn hóa audio')
        raw=run(['ffprobe','-v','error','-show_entries','format=duration','-of','json',src],30)
        duration=float(json.loads(raw)['format']['duration'])
        if not 0<duration<=MAX_SECONDS: raise ValueError(f'Chỉ hỗ trợ audio tối đa {MAX_SECONDS} giây.')
        audio=folder/'input.wav'
        try: ff(src,audio)
        except RuntimeError as e: raise ValueError('Không đọc được âm thanh trong tệp. Hãy chọn audio hoặc video có tiếng, không bị hỏng.') from e
        src.unlink()
        if MODE=='lite':
            update(j,progress=30,message='Xử lý bộ lọc DSP — không phải AI')
            for name,filter in {'vocals':'pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1,highpass=f=180,lowpass=f=5000','instrumental':'pan=stereo|c0=0.5*c0-0.5*c1|c1=0.5*c1-0.5*c0','bass':'lowpass=f=180','kick':'lowpass=f=100','hihat':'highpass=f=7500','clap':'highpass=f=900,lowpass=f=5000','melody':'highpass=f=250,lowpass=f=3500','pluck':'highpass=f=1200,lowpass=f=6500'}.items():
                put(name,audio,filter,'DSP / không tách nguồn')
            warnings.append('Chế độ Free DSP chỉ lọc tần số và kênh stereo; không phải stem AI. Không xuất drum, piano, guitar, snare, cymbals, toms riêng.')
        else:
            update(j,progress=20,message='AI Demucs: tách 6 stem (CPU)')
            base=demucs(audio,folder/'demucs','htdemucs_6s')
            for name in ('vocals','drums','bass','piano','guitar','other'): put(name,base/(name+'.wav'))
            update(j,progress=55,message='Tạo instrumental và tách bộ trống')
            ins=['drums','bass','piano','guitar','other']; args=['ffmpeg','-nostdin','-loglevel','error','-y']
            for n in ins: args+=['-i',out/(n+'.wav')]
            run(args+['-filter_complex','amix=inputs=5:normalize=0,alimiter=limit=0.98:level=false','-c:a','pcm_s16le',out/'instrumental.wav'],180); kinds['instrumental']='Tổng hợp AI'
            try:
                repo=Path(os.getenv('DRUM_MODEL_DIR','/opt/drum-model')); repo.mkdir(parents=True,exist_ok=True)
                if not list(repo.glob('49469ca8*.th')):
                    tmp=repo/'download.part'
                    try:
                        run(['gdown','1-Dm666ScPkg8Gt2-lK3Ua0xOudWHZBGC','-O',tmp],240)
                        tmp.replace(repo/'49469ca8.th')
                    finally: tmp.unlink(missing_ok=True)
                d=demucs(out/'drums.wav',folder/'drumsep','49469ca8',repo)
                aliases={'kick':('kick','bombo'),'snare':('snare','redoblante'),'cymbals':('cymbals','cymbal','platillos','hh-cymbals','hh_cymbals'),'toms':('toms','tom')}
                available={p.stem.lower():p for p in d.glob('*.wav')}
                for name,keys in aliases.items():
                    path=next((available[k] for k in keys if k in available),None)
                    if path is not None: put(name,path)
                    else: warnings.append('DrumSep không trả về '+name)
            except Exception:
                logging.exception('DrumSep unavailable'); warnings.append('DrumSep không chạy được hoặc không tải được model; các lớp trống thiếu được thay bằng bộ lọc gần đúng.')
            for n,f in {'kick':'lowpass=f=110','snare':'highpass=f=180,lowpass=f=6000','cymbals':'highpass=f=6000','toms':'highpass=f=70,lowpass=f=350'}.items():
                if n not in kinds: put(n,out/'drums.wav',f,'DSP / gần đúng')
            update(j,progress=80,message='Trích xuất hi-hat, clap, melody và pluck')
            put('hihat',out/'cymbals.wav','highpass=f=7500','DSP / gần đúng')
            put('clap',out/'snare.wav','highpass=f=900,lowpass=f=5500','DSP / gần đúng')
            put('melody',out/'other.wav','highpass=f=220,lowpass=f=4500','DSP / gần đúng')
            put('pluck',out/'other.wav','highpass=f=900,lowpass=f=6500,acompressor=threshold=0.12:ratio=2:attack=3:release=60','DSP / gần đúng')
            warnings.append('Hi-hat, clap, melody, pluck là lớp lọc gần đúng, có thể lẫn nhạc cụ khác; các lớp phụ chồng lấp stem chính, không cộng tất cả để tái tạo mix.')
        update(j,progress=93,message='Đóng gói WAV thành ZIP')
        manifest={'mode':MODE,'stems':kinds,'warnings':warnings,'sample_rate':44100,'bit_depth':16}
        with zipfile.ZipFile(folder/'stems.zip','w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            for p in out.glob('*.wav'): z.write(p,p.name)
            z.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2))
        tracks=[{'name':n,'label':LABELS[n],'kind':k,'url':f'/api/jobs/{j}/files/{n}.wav'} for n,k in kinds.items()]
        update(j,status='done',progress=100,message='Hoàn tất',tracks=tracks,warnings=warnings,zip=f'/api/jobs/{j}/files/stems.zip',finished=time.time())
    except Exception as e:
        logging.exception('Job failed'); update(j,status='error',message=str(e) if isinstance(e,ValueError) else 'Không xử lý được audio. Kiểm tra định dạng, RAM và Render Logs.',finished=time.time())
    finally:
        for p in folder.iterdir():
            if p.name not in ('stems','stems.zip'):
                if p.is_dir(): shutil.rmtree(p,ignore_errors=True)
                else: p.unlink(missing_ok=True)

def cleanup():
    while True:
        time.sleep(60)
        with LOCK:
            old=[j for j,x in JOBS.items() if x.get('finished',time.time())<time.time()-TTL]
            for j in old: JOBS.pop(j,None); shutil.rmtree(ROOT/j,ignore_errors=True)
threading.Thread(target=cleanup,daemon=True).start()

@app.before_request
def auth():
    if PASSWORD and request.path.startswith('/api/jobs'):
        # audio links use unguessable job IDs; only job creation requires access key
        if request.method=='POST' and request.headers.get('X-App-Password')!=PASSWORD: return jsonify(error='Sai mã truy cập'),401

@app.get('/')
def index(): return render_template('index.html',mode=MODE,max_seconds=MAX_SECONDS,protected=bool(PASSWORD))
@app.get('/health')
def health(): return jsonify(ok=True,mode=MODE)
@app.errorhandler(RequestEntityTooLarge)
def large(e): return jsonify(error='File quá lớn (tối đa 50 MB).'),413
@app.post('/api/jobs')
def create():
    f=request.files.get('audio'); ext=Path(f.filename or '').suffix.lower() if f else ''
    if not f: return jsonify(error='Chưa chọn tệp âm thanh hoặc video.'),400
    if ext not in EXTS: return jsonify(error='Định dạng không hỗ trợ. Chọn MP3, WAV, M4A, FLAC, MP4, MOV hoặc tệp âm thanh/video tương thích. Không chọn ZIP hay IPA.'),400
    j=uuid.uuid4().hex
    with LOCK:
        if sum(x['status'] in ('queued','running') for x in JOBS.values())>=2 or len(JOBS)>=12: return jsonify(error='Máy chủ đang bận. Thử lại sau.'),429
        JOBS[j]={'status':'queued','progress':0,'message':'Đang xếp hàng','tracks':[]}
    folder=ROOT/j; folder.mkdir(); src=folder/('upload'+ext)
    try:
        f.save(src)
        if src.stat().st_size>50*1024*1024: raise ValueError('File quá lớn.')
        POOL.submit(process,j,src)
    except Exception:
        with LOCK: JOBS.pop(j,None)
        shutil.rmtree(folder,ignore_errors=True); return jsonify(error='Không lưu được file hoặc file quá lớn.'),400
    return jsonify(id=j),202
@app.get('/api/jobs/<j>')
def status(j):
    with LOCK:
        if j not in JOBS: abort(404)
        return jsonify(JOBS[j])
@app.get('/api/jobs/<j>/files/<name>')
def file(j,name):
    with LOCK:
        if j not in JOBS or JOBS[j]['status']!='done': abort(404)
    if name=='stems.zip': return send_from_directory(ROOT/j,name,as_attachment=True)
    if name not in {n+'.wav' for n in LABELS}: abort(404)
    return send_from_directory(ROOT/j/'stems',name,as_attachment=request.args.get('download')=='1',conditional=True)
if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.getenv('PORT','10000')))
