"""Library owns its suggestions; legacy values remain available as fallback."""
from backend.services.feature_config import FeatureConfig
def suggestions():
    return FeatureConfig('prompt_library',legacy='utilities.json',keys=('library_model_suggestions','library_encoder_suggestions')).read()
