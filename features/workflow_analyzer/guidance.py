"""General guidance, never a claim that a custom node follows stock semantics."""
GUIDES={
 'steps':('MEDIUM','反復回数。少なくすると短時間、多くすると処理時間が増える傾向。品質向上は保証されない。'),
 'cfg':('HIGH IMPACT','条件付けの強さ。高すぎると飽和・破綻する場合がある。蒸留モデルでは推奨値が異なる。'),
 'denoise':('HIGH IMPACT','一般に低くすると入力latentを維持、高くすると変更量が増える。人物・服装の変化に注意。'),
 'seed':('MEDIUM','乱数の初期値。同じ条件でもseed変更で構図等が変化する。比較では固定する。'),
 'noise_seed':('MEDIUM','乱数seed。比較時は固定する。'),
 'width':('HIGH IMPACT','横解像度。増やすとpixel数、メモリ・処理量が増える傾向。'),
 'height':('HIGH IMPACT','縦解像度。増やすとpixel数、メモリ・処理量が増える傾向。'),
 'batch_size':('HIGH IMPACT','同時生成数。増やすとメモリ・処理量が増える傾向。'),
 'batch':('HIGH IMPACT','同時処理数。Custom Nodeの意味を確認する。'),
 'frames':('HIGH IMPACT','frame数。増やすと処理時間・メモリ負荷が増える傾向。'),
 'frame_count':('HIGH IMPACT','frame数。増やすと処理時間・メモリ負荷が増える傾向。'),
 'length':('HIGH IMPACT','長さ。動画frame数かどうかNode仕様を確認する。'),
 'fps':('MEDIUM','出力fpsでは再生速度・長さに影響。生成frame数とは区別する。'),
 'frame_rate':('MEDIUM','出力fpsでは再生速度・長さに影響する。'),
 'sampler_name':('HIGH IMPACT','Sampling方式。結果と適切なstepsが変わる。モデル互換性を確認。'),
 'scheduler':('HIGH IMPACT','Noise schedule。モデルとSamplerの組合せで挙動が変わる。'),
 'strength':('HIGH IMPACT','適用強度。何を適用する強度かはNode仕様を確認。'),
 'strength_model':('HIGH IMPACT','一般にLoRAのモデル側強度。高すぎると過剰な特徴が出る場合がある。'),
 'strength_clip':('HIGH IMPACT','一般にLoRAのtext encoder側強度。モデル側と別に比較する。'),
 'guidance':('HIGH IMPACT','条件付け強度。cfgと同じ意味とは限らない。'),
 'start_percent':('HIGH IMPACT','制御開始の割合。end_percentとの順序を維持する。'),
 'end_percent':('HIGH IMPACT','制御終了の割合。start_percentとの順序を維持する。'),
 'scale_by':('HIGH IMPACT','拡大倍率。縦横2倍ならpixel数は4倍。'),
 'filename_prefix':('LOW IMPACT','保存名・出力整理に影響。通常は生成画素に影響しない。'),
}
def guidance(key):
 if key.endswith(('_name','_model')) and key not in GUIDES:return ('HIGH IMPACT','モデル・方式の変更は互換性と出力に大きく影響する場合がある。Node仕様を確認。')
 return GUIDES.get(key,('UNKNOWN','意味は未確定。Custom Nodeの仕様を確認する。位置番号だけから意味を推測しない。'))
