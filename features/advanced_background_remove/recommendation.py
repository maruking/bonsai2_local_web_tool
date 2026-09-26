from .discovery import executable

def recommend(characteristics,states):
    available=executable(states);ids={s['kind'] for s in available};reasons=[];manual=False
    if characteristics['alpha_already_present'] and characteristics['transparent_background_likely']:
        return dict(recommended='INSPECT_ONLY',fallback='MANUAL_ONLY',manual_review_required=True,reasons=['Existing alpha and transparent border: inspect before another removal pass'],available_backend_ids=[s['id'] for s in available])
    if characteristics['hair_like_fine_edge_likely'] or characteristics['semi_transparent_pixels_likely']:
        reasons.append('Fine or semi-transparent edges are only a proxy; inspect hair, lace and small accessories');manual=True
    if characteristics['complex_background_likely']:
        reasons.append('Complex border: inspect retained background and missing subject');manual=True
    if characteristics['multiple_subjects_likely'] or characteristics['subject_touches_edge']:
        reasons.append('Possible multiple subjects or edge contact; verify silhouette');manual=True
    if characteristics['low_contrast_foreground_background']:reasons.append('Low foreground/background contrast');manual=True
    if 'BIREFNET' in ids and (characteristics['hair_like_fine_edge_likely'] or characteristics['complex_background_likely']):kind='BIREFNET'
    elif 'EXISTING_BG_REMOVE' in ids:kind='EXISTING_BG_REMOVE'
    elif 'BIREFNET' in ids:kind='BIREFNET'
    else:kind='MANUAL_ONLY';manual=True;reasons.append('No executable background backend is configured')
    fallback=next((s['kind'] for s in available if s['kind']!=kind and s['engine']!=next((x['engine'] for x in available if x['kind']==kind),None)),'MANUAL_ONLY')
    if characteristics['plain_background_likely']:reasons.append('Uniform border favors the configured lightweight remover')
    return dict(recommended=kind,fallback=fallback,manual_review_required=manual,reasons=reasons,available_backend_ids=[s['id'] for s in available])
