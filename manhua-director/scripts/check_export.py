"""Read-only decode audit of a review cut or paired deliveries. Requires PyAV."""
import argparse
import json
import sys
from pathlib import Path
import av

def audit(path,hd,fps):
    with av.open(str(path)) as f:
        if len(f.streams.video)!=1 or len(f.streams.audio)!=1:
            raise ValueError("需核对音视频轨数 "+path.name)
        v,a=f.streams.video[0],f.streams.audio[0]
        target=(1920,1080) if hd else (854,480)
        issues=[]
        if (v.width,v.height)!=target:
            issues.append("尺寸与预设不一致")
        if v.codec_context.name!="h264" or a.codec_context.name!="aac" or a.rate!=48000 or a.codec_context.channels!=2:
            issues.append("核对 H.264 / AAC 48 kHz 双声道")
        if not v.average_rate or abs(float(v.average_rate)-fps)>0.002:
            issues.append("帧率与工程不一致")
        start=[None,None]
        count=[0,0]
        errors=[0,0]
        for frame in f.decode(video=0,audio=0):
            i=int(isinstance(frame,av.AudioFrame))
            if frame.pts is None or frame.is_corrupt:
                raise ValueError("时间戳缺失或坏帧 "+path.name)
            if start[i] is None:
                start[i]=frame.time
            rate=a.rate if i else fps
            if abs(frame.time-start[i]-count[i]/rate)>0.001:
                errors[i]+=1
            count[i]+=frame.samples if i else 1
        if not all(count):
            raise ValueError("存在空轨 "+path.name)
        if any(errors):
            issues.append("检测到时间戳不连续")
        if abs(start[0]-start[1])>1/fps or abs(count[0]/fps-count[1]/a.rate)>1/fps:
            issues.append("音画起点或时长有偏差")
        if v.frames and v.frames!=count[0]:
            issues.append("声明帧数和解码帧数不符")
        return dict(file=path.name,size=[v.width,v.height],fps=float(v.average_rate or 0),
                    frames=count[0],seconds=round(count[0]/fps,4),audio_samples=count[1],start=start,
                    timestamp_errors=errors,issues=issues)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("master",type=Path)
    ap.add_argument("--clean",type=Path)
    ap.add_argument("--review",action="store_true",help="expect a 480p review file")
    ap.add_argument("--fps",type=float,default=24)
    ap.add_argument("--frames",type=int,help="locked timeline frame count")
    a=ap.parse_args()
    if a.clean and a.master.samefile(a.clean):
        raise SystemExit("两版使用了同一文件")
    data=[audit(p,not a.review,a.fps) for p in [a.master,a.clean] if p]
    for row in data:
        if row["frames"]!=(a.frames or data[0]["frames"]):
            row["issues"].append("帧数与锁定版不符")
    print(json.dumps(data,ensure_ascii=False,indent=2))
    return int(any(x["issues"] for x in data))

if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
