from __future__ import annotations
import argparse
from .app import generate


def main():
    ap=argparse.ArgumentParser(description="GachiCAM W1/W3/W4/W5/W6 prototype")
    ap.add_argument("dxf")
    ap.add_argument("-o","--output",default="output")
    ap.add_argument("-m","--machines",nargs="+",choices=["W1","W3","W4","W5","W6"],default=["W1","W5"])
    a=ap.parse_args()
    job,outs=generate(a.dxf,a.output,a.machines)
    print(f"Material: {job.workpiece.material}, thickness: {job.workpiece.thickness}")
    for d in job.diagnostics: print("WARN:",d)
    for k,v in outs.items(): print(f"{k}: {v}")

if __name__=="__main__": main()
