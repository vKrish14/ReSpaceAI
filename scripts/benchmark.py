from __future__ import annotations
import json,time,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from application.backend.layout_engine import generate,validate
def main():
    pieces=[{'id':str(i),'name':f'Piece {i}','width':.65+(i%3)*.25,'depth':.6+(i%2)*.2,'quantity':1} for i in range(8)]
    t=time.perf_counter(); layouts=generate(pieces,7,5,clearance=.45,seed=2026,count=5); elapsed=time.perf_counter()-t
    report={'benchmark':'seeded layout generation','items':len(pieces),'valid_layouts':len(layouts),'seconds':round(elapsed,3),'all_valid':all(not validate(x,7,5,clearance=.45) for x in layouts),'model_inference':'not run; optional weights not present'}
    out=ROOT/'benchmarks/layout_benchmark.json';out.write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()
