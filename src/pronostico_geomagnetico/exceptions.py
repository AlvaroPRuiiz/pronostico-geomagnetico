class OmniLoadError(Exception):
    """Error al cargar un archivo de datos OMNI."""
    
class OmniValidationError(Exception):
    """Error al validar los datos OMNI."""

class AIClientError(Exception):
    """Error al llamar al cliente de IA (Hugging Face o Groq)."""
