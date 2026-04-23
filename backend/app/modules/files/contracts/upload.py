from pydantic import BaseModel


class UploadedFileResponse(BaseModel):
    object_key: str
    access_url: str
