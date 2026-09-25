"""Evidence-specific issues and review candidates; no invented overall score."""
import uuid
CATEGORIES=('FACE','HANDS','BODY','HAIR','CLOTHING','ACCESSORY','BACKGROUND','TEXT','COMPOSITION','LIGHTING','COLOR','ALPHA','IDENTITY','PROMPT_MISMATCH','OTHER')
SEVERITIES=('INFO','LOW','MEDIUM','HIGH')
FIXES={'FACE':'FaceDetailerまたは局所再生成を手動比較。','HANDS':'手の領域を目視確認し、必要なら局所inpaint。','CLOTHING':'衣服境界を目視確認し、局所inpaint案を検討。','IDENTITY':'referenceとLOCKを再確認し、低denoise等を手動比較。','COMPOSITION':'意図したcropか確認し、必要ならcrop/再生成。','TEXT':'意図した文字か確認し、不要ならnegative/avoid候補へ。','ALPHA':'透過の意図と合成背景を確認。'}
def issue(category,severity,observation,source='DETERMINISTIC',confidence=None,region='whole image',**extra):
 return dict(id=uuid.uuid4().hex,category=category,severity=severity,source=source,confidence=confidence,observation=observation,region=region,status='Accepted',suggested_fix=FIXES.get(category,'根拠を目視確認し、1条件ずつ手動で再比較。'),negative_candidate=None,avoid_candidate=None,retry_condition=observation,mask_asset_id=None,bbox=None,**extra)
def technical_issues(m):
 out=[]
 if m['transparent_fraction']>.999:out.append(issue('ALPHA','HIGH','計測画像がほぼ完全に透明。可視出力を確認。',confidence=1))
 elif m['border_transparency']>.05:out.append(issue('ALPHA','INFO','外周に透過があります。意図した切抜きなら問題ではありません。'))
 if min(m['width'],m['height'])<256:out.append(issue('COMPOSITION','LOW','短辺256px未満。用途に十分な解像度か確認。'))
 if m['blur_score'] is not None and m['blur_score']<20:out.append(issue('OTHER','LOW','低いLaplacian分散。blur候補ですが、平坦な図・意図したボケでも低くなります。'))
 for key,label in [('clipped_highlights','白に近い画素'),('crushed_shadows','黒に近い画素')]:
  if m[key] is not None and m[key]>.2:out.append(issue('LIGHTING','LOW',label+'が可視画素の20%超。意図した背景・露出か確認。'))
 for f in m.get('faces',[]):
  x,y,w,h=f['normalized_bbox']
  if min(x,y,1-x-w,1-y-h)<.02:out.append(issue('COMPOSITION','LOW','顔候補が外周付近。意図したcropか確認。',region='face',bbox=f['normalized_bbox']))
 return out
def candidate(issues,semantic=False):
 active=[i.get('override_severity',i['severity']) for i in issues if i['status']!='Dismissed']
 if 'HIGH' in active:return 'RETRY'
 if 'MEDIUM' in active or not semantic:return 'REVIEW'
 return 'PASS'
