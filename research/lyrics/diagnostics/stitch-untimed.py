from lyrics_pipeline.chunking import Chunk,stitch
from lyrics_pipeline.text import Token,tokenize,render
from pathlib import Path
import json
merged,report=stitch([Chunk(0,30),Chunk(20,50)],[[Token('甲',5,6)],tokenize('丙丁戊')]);out={'previous':'甲','next_untimed':'丙丁戊','merged':render(merged),'report':report}
Path('review-results/stitch-untimed-probe.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));print(out)
