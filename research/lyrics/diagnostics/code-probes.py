"""Independent bounded probes; does not modify the implementation or test suite."""
import json,subprocess,sys,hashlib
from pathlib import Path
import numpy as np
from lyrics_pipeline.text import Token,tokenize,render
from lyrics_pipeline.output import fmt_time,write_outputs
from lyrics_pipeline.aligner import _assign_times,_make_monotonic
from lyrics_pipeline.resolve import diff,resolve_llm,resolve_acoustic_llm,resolve_repetition
from lyrics_pipeline.lyrics import parse_lyrics
out={}
for text in ['ＡＢＣ，こんにちは！','가나다 가','人・愛','Hello—world','パーティー']:
 out.setdefault('unicode_roundtrip',[]).append({'input':text,'output':render(tokenize(text))})
out['lrc_rounding']={str(t):fmt_time(t) for t in [59.999,119.999]}
# Short overlap hop may repeatedly snap backwards to the identical quiet point.
code='from lyrics_pipeline.chunking import plan_chunks; import numpy as np; print(plan_chunks(np.zeros(60*16000),"overlap",30,29))'
try:
 p=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,timeout=3);out['chunk_progress']={'returncode':p.returncode,'output':p.stdout,'error':p.stderr}
except subprocess.TimeoutExpired:out['chunk_progress']='TIMEOUT at 3 seconds for silence, chunk_sec=30, overlap_sec=29'
# Mapping replacement characters is treated as a verified estimate.
t=[Token('甲')];_assign_times(t,['乙'],[(1,2)],0);out['replacement_mapping']=[x.to_dict() for x in t]
# Unicode length expansion must not index a map built before normalization.
try:
 t=[Token('ffi')];_assign_times(t,['ﬃ'],[(1,2)],0);out['normalized_words']=[x.to_dict() for x in t]
except Exception as e:out['normalized_words']=repr(e)
# Monotonic repair is not bounded by audio duration and preserves long ends.
t=[Token('a',0,0.5),Token('b',10,100),Token('c',1,1.1)];_make_monotonic(t);out['monotonic_ends']=[x.to_dict() for x in t]
class Llm:
 def choose(self,d,language):return {c.id:{'choice':'a','reason':'grammar'} for c in d.conflicts}
d=diff(tokenize('甲乙'),tokenize('甲丙'));resolve_llm(d,Llm(),'Chinese');out['llm_confidence']=[c.to_dict() for c in d.conflicts]
# LRC global offset currently ignored.
p=Path('review-results/offset-probe.lrc');p.write_text('[offset:1000]\n[00:10.00]甲\n');out['lrc_offset']=[vars(x) for x in parse_lyrics(p)]
Path('review-results/code-probes.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
print(json.dumps(out,ensure_ascii=False,indent=2))
files=[p for d in ['src','tests'] for p in Path(d).rglob('*.py')]+[Path('pyproject.toml'),Path('uv.lock')]
Path('review-results/source-sha256.json').write_text(json.dumps({str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},indent=2))
