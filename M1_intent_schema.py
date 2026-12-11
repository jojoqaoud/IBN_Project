from pydantic import BaseModel, Field, model_validator
from typing import Literal, Optional

class NetworkIntent(BaseModel):
    id: Optional[int] = Field(default=None, ge=1)

    type: Literal[
        "block",
        "allow",
        "isolate",
        "route_via",
        "limit_bandwidth"
    ]

    src: Optional[str] = Field(default=None, min_length=1)
    dst: Optional[str] = Field(default=None, min_length=1)
    target: Optional[str] = Field(default=None, min_length=1)
    via: Optional[str] = Field(default=None, min_length=1)
    mbps: Optional[float] = Field(default=None, gt=0)
    explicit: Optional[bool] = None

    @model_validator(mode="after")
    def check_required_fields(self):
        if self.type in ["block", "allow"]:
            if not self.src or not self.dst:
                raise ValueError("src and dst are required")

            if self.target is not None or self.via is not None or self.mbps is not None:
                raise ValueError("target, via, and mbps are not allowed for this type")

        elif self.type == "isolate":
            if not self.target:
                raise ValueError("target is required")

            if self.src is not None or self.dst is not None or self.via is not None or self.mbps is not None:
                raise ValueError("src, dst, via, and mbps are not allowed for isolate")

        elif self.type == "route_via":
            if not self.src or not self.dst or not self.via:
                raise ValueError("src, dst, and via are required")

            if self.target is not None or self.mbps is not None:
                raise ValueError("target and mbps are not allowed for route_via")

        elif self.type == "limit_bandwidth":
            if not self.src or not self.dst or self.mbps is None:
                raise ValueError("src, dst, and mbps are required")

            if self.target is not None or self.via is not None:
                raise ValueError("target and via are not allowed for limit_bandwidth")

        return self

    model_config = {"extra": "forbid"}
