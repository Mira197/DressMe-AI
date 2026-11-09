"""Explicit localhost-only single-profile demo; existing API and agent reused."""
import os
import socket


def main():
    # No implicit cloud consent, file changes or model downloads.
    # Preserve the operator's explicit authorization; default remains local-only.
    os.environ.setdefault('BO4_FARAH_ALLOW_GROQ_API','0')
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1'
    with socket.socket() as probe:
        try:probe.bind(('127.0.0.1',8764))
        except OSError:
            raise SystemExit('Port 8764 occupied. Identify and stop only the previous BO4 API before restarting.')
    import torch
    torch.set_num_threads(min(4,os.cpu_count() or 1))
    import uvicorn
    from .bo4_farah_api import create_app
    app=create_app(load_trained_compatibility=True,local_visual_demo=True)
    print('BO4 local demo: http://127.0.0.1:8764/docs | single local profile, no authentication | Groq allowed: '
          + str(os.environ['BO4_FARAH_ALLOW_GROQ_API']=='1'))
    uvicorn.run(app,host='127.0.0.1',port=8764,workers=1,access_log=False)


if __name__=='__main__':main()
