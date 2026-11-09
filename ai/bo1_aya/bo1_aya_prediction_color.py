"""Optional global photometric response, never a hidden-surface texture generator.

Positive RGB gains preserve spatial ordering. No pixel, logo, motif, segmentation
or high-frequency content is copied onto unobserved surfaces. Estimated from one
visible region; held-out visible validation is NOT proof of the real rear color.
"""
import numpy as np


def estimate_response(predicted, observed, core, vertices):
    y,x=np.indices(core.shape)
    train=core&(((x//16+y//16)%2)==0)
    test=core&~train
    identity=np.ones(3)
    if min(int(train.sum()),int(test.sum()))<256:
        return identity,{'accepted':False,'reason':'insufficient_visible_pairs'}
    p,t=predicted[train],observed[train]
    ratios=[]
    for channel in range(3):
        valid=p[:,channel]>.01
        if valid.sum()<128:
            return identity,{'accepted':False,'reason':'insufficient_channel_signal'}
        ratios.append(float(np.median(t[valid,channel]/p[valid,channel])))
    # Bounded two-stop response with no clipping anywhere on the predicted mesh.
    upper=np.minimum(4.,1/np.maximum(vertices.max(axis=0),1e-9))
    candidates={'exposure':np.clip(np.full(3,float(np.median(ratios))),.25,upper),
                'rgb_response':np.clip(ratios,.25,upper)}
    pv,tv=predicted[test],observed[test]
    before=float(np.mean(np.abs(pv-tv)))
    # Require non-regression on dark/achromatic and each dominant color group,
    # so a black cosmetic tube cannot dominate the validation of its red tip.
    chroma=np.ptp(tv,axis=1)
    groups=np.where(chroma>.08,np.argmax(tv,axis=1),3)
    if (tv.mean(axis=1)<.03).any():groups=np.where(tv.mean(axis=1)<.03,4,groups)
    results={};winner=None;best=before
    for name,gain in candidates.items():
        after=float(np.mean(np.abs(pv*gain-tv)))
        checks={}
        for group in np.unique(groups):
            mask=groups==group
            if mask.sum()<32:continue
            a=float(np.mean(np.abs(pv[mask]-tv[mask])))
            b=float(np.mean(np.abs(pv[mask]*gain-tv[mask])))
            checks[str(int(group))]={'before':a,'after':b,'pixels':int(mask.sum())}
        accepted=after<before*.95 and all(c['after']<=c['before']+1e-6 for c in checks.values())
        results[name]={'gain':gain.tolist(),'validation_mae':after,'accepted':accepted,'groups':checks}
        if accepted and after<best:best=after;winner=name
    chosen=identity if winner is None else candidates[winner]
    return chosen,{'accepted':winner is not None,'selected':winner,'gains':chosen.tolist(),
        'visible_validation_mae_before':before,'visible_validation_mae_after':best,
        'train_visible_pixels':int(train.sum()),'held_out_visible_pixels':int(test.sum()),
        'candidates':results,'unseen_color_accuracy_measured':False,
        'limitation':'Single-photo global response extrapolation; different rear materials remain unknown.'}
