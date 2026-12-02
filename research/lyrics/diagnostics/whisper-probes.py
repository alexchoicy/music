"""Uncapped Whisper probes on digital silence and reference-unlyricized song intro."""
import argparse
from pathlib import Path
import json,time,platform,sys,importlib.metadata as im
import numpy as np
import torch
from lyrics_pipeline.whisper import WhisperEngine
from lyrics_pipeline.audio import load_audio,segment
from lyrics_pipeline.gpu import Profiler
from lyrics_pipeline.separation import file_digest, SEPARATORS
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--silence-only', action='store_true', help='skip the song intro and vocal stems')
args = parser.parse_args()
root=Path('review-results/whisper-addendum')
root.mkdir(parents=True, exist_ok=True)
env={'python':sys.version,'platform':platform.platform(),'gpu':torch.cuda.get_device_name(0),'total_gib':torch.cuda.get_device_properties(0).total_memory/2**30,'torch':torch.__version__,'cuda_runtime':torch.version.cuda,'versions':{n:im.version(n) for n in ['qwen-asr','transformers','audio-separator','rapidfuzz','pykakasi','opencc']},'cap':None}
root.joinpath('environment.json').write_text(json.dumps(env,indent=2))
rows=[];profiles={}
intros={}
if not args.silence_only:
    wav=load_audio('../../Test/2 - 1 誘惑的街.flac'); intro=segment(wav,0,20)
    digest=file_digest(Path('../../Test/2 - 1 誘惑的街.flac'))
    intros['raw']=intro
    for variant in ['melband','bsroformer']:
        stem=next((Path('.cache/stems')/digest).glob(Path(SEPARATORS[variant]).stem+'.vocals.wav'))
        intros[variant]=segment(load_audio(stem),0,20)
for backend in ['whisper-large-v3','whisper-large-v3-turbo']:
    engine=WhisperEngine(backend);prof=Profiler()
    for lang in ['Japanese','Korean','Chinese','Cantonese']:
        with prof.stage('digital-silence:'+lang):text=engine.transcribe([np.zeros(16000*10,dtype=np.float32)],language=lang)[0].text
        rows.append({'backend':backend,'clip':'10 s exact digital silence','language':lang,'text':text,'rms':0.0})
        print(json.dumps(rows[-1],ensure_ascii=False),flush=True)
    for variant, clip in intros.items():
        with prof.stage('song-intro:'+variant):text=engine.transcribe([clip],language='Chinese')[0].text
        rows.append({'backend':backend,'clip':'誘惑的街 '+variant+' 0–20 s (reference first lyric at 40 s; instrumental status not human-verified)','language':'Chinese','text':text,'rms':float(np.sqrt(np.mean(clip**2)))})
        print(json.dumps(rows[-1],ensure_ascii=False),flush=True)
    profiles[backend]=prof.to_dict()
    root.joinpath('probes.json').write_text(json.dumps({'environment':env,'rows':rows,'profiles':profiles},ensure_ascii=False,indent=2))
    engine.close()
