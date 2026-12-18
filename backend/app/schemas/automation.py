"""自动化请求模型：模板与执行申请。"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ActionType = Literal["CONFIG_PUSH", "SCRIPT", "PATCH_UPGRADE", "HEALTH_CHECK"]
RiskLevel = Literal["LOW", "MEDIUM", "HIGH"]
TemplateStatus = Literal["ACTIVE", "DISABLED"]
FinishStatus = Literal["SUCCEEDED", "FAILED"]

CODE_FIELD = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")


class TemplateCreate(BaseModel):
    """新建自动化模板。"""

    model_config = ConfigDict(extra="forbid")

    code: str = CODE_FIELD
    name: str = Field(min_length=2, max_length=200)
    action_type: ActionType
    risk_level: RiskLevel = "MEDIUM"
    target_scope: str | None = Field(default=None, max_length=200)
    content: str | None = Field(default=None, max_length=4000)
    status: TemplateStatus = "ACTIVE"
    description: str | None = Field(default=None, max_length=500)


class TemplateUpdate(BaseModel):
    """更新模板：编码与动作类型不可修改。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    risk_level: RiskLevel | None = None
    target_scope: str | None = Field(default=None, max_length=200)
    content: str | None = Field(default=None, max_length=4000)
    status: TemplateStatus | None = None
    description: str | None = Field(default=None, max_length=500)


class ExecutionCreate(BaseModel):
    """提交自动化执行申请，进入待审批状态。"""

    model_config = ConfigDict(extra="forbid")

    template_id: UUID | None = None
    asset_id: UUID | None = None
    title: str = Field(min_length=1, max_length=300)
    parameters: dict | None = None


class ExecutionDecision(BaseModel):
    """审批意见，同意与驳回共用。"""

    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)


class ExecutionFinish(BaseModel):
    """登记执行结果；失败时必须填写原因。"""

    model_config = ConfigDict(extra="forbid")

    status: FinishStatus
    result: str | None = Field(default=None, max_length=1000)
