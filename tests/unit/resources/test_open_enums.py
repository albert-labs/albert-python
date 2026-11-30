"""Unit tests ensuring response models tolerate unknown enum values from the API (#897)."""

import pytest
from pydantic import ValidationError

from albert.core.shared.enums import SecurityClass, Status
from albert.resources.acls import ACL, AccessControlLevel
from albert.resources.batch_data import BatchDataColumn
from albert.resources.btinsight import BTInsight, BTInsightCategory, BTInsightState
from albert.resources.btmodel import BTModel, BTModelSessionCategory, BTModelState
from albert.resources.custom_templates import CustomTemplateSearchItem
from albert.resources.data_columns import DataColumnSearchItem, DataColumnSearchItemDataTemplate
from albert.resources.design_model_configs import DesignModelConfig, DesignModelConfigState
from albert.resources.design_spaces import DesignSpace, DesignSpaceState
from albert.resources.documents import DocumentState, DocumentVersion
from albert.resources.hazards import HazardSymbol, HazardSymbolStatus
from albert.resources.lots import Lot, LotStatus
from albert.resources.notebooks import NotebookSearchItem
from albert.resources.parameter_groups import ParameterGroup
from albert.resources.parameters import ParameterSearchItem, ParameterSearchItemLink
from albert.resources.smart_datasets import SmartDataset, SmartDatasetBuildState
from albert.resources.tags import Tag
from albert.resources.tasks import PropertyTask, TaskPriority, TaskState
from albert.resources.users import User, UserClass
from albert.resources.worker_jobs import WorkerJob, WorkerJobState
from albert.resources.workflows import WorkflowSearchItem


def test_tag_accepts_unknown_status_from_api():
    """Reproduces #897: Tag accepts unknown future statuses while keeping known ones as Status."""
    known = Tag.model_validate({"name": "x", "albertId": "TAG1", "status": "active"})
    assert known.status is Status.ACTIVE

    archived = Tag.model_validate({"name": "x", "albertId": "TAG1", "status": "archived"})
    assert archived.status == "archived"
    assert type(archived.status) is str
    assert (
        archived.model_dump(by_alias=True, mode="json", exclude_none=True)["status"] == "archived"
    )

    with pytest.raises(ValidationError):
        Tag.model_validate({"name": "x", "albertId": "TAG1", "status": 99})


def test_search_and_response_status_fields_accept_unknown_values():
    """Search/response status and security class fields tolerate unknown strings and preserve enums."""
    assert BatchDataColumn.model_validate({"status": "active"}).status is Status.ACTIVE
    assert (
        BatchDataColumn.model_validate({"status": "pending_archive"}).status == "pending_archive"
    )

    tpl_item = CustomTemplateSearchItem.model_validate(
        {
            "name": "t",
            "albertId": "CT1",
            "createdByName": "User",
            "createdAt": "2026-01-01T00:00:00Z",
            "status": "future",
            "resourceClass": "internal",
        }
    )
    assert tpl_item.status == "future"
    assert tpl_item.resource_class == "internal"
    assert (
        CustomTemplateSearchItem.model_validate(
            {
                "name": "t",
                "albertId": "CT1",
                "createdByName": "User",
                "createdAt": "2026-01-01T00:00:00Z",
                "resourceClass": "restricted",
            }
        ).resource_class
        is SecurityClass.RESTRICTED
    )

    dc_tpl = DataColumnSearchItemDataTemplate.model_validate(
        {"id": "DT1", "name": "dt", "status": "deprecated"}
    )
    assert dc_tpl.status == "deprecated"
    assert (
        DataColumnSearchItem.model_validate(
            {"id": "DC1", "name": "dc", "status": "retired"}
        ).status
        == "retired"
    )
    assert NotebookSearchItem.model_validate({"name": "nb", "status": "locked"}).status == "locked"
    assert (
        ParameterSearchItemLink.model_validate({"id": "P1", "status": "draft"}).status == "draft"
    )
    assert (
        ParameterSearchItem.model_validate({"id": "P1", "name": "p", "status": "archived"}).status
        == "archived"
    )

    wf_item = WorkflowSearchItem.model_validate(
        {"name": "wf", "albertId": "WF1", "status": "archived", "resourceClass": "external"}
    )
    assert wf_item.status == "archived"
    assert wf_item.resource_class == "external"

    assert (
        HazardSymbol.model_validate({"id": "SYM1", "name": "GHS01", "status": "pending"}).status
        == "pending"
    )
    assert (
        HazardSymbol.model_validate({"id": "SYM1", "name": "GHS01", "status": "active"}).status
        is HazardSymbolStatus.ACTIVE
    )
    assert (
        Lot.model_validate(
            {"parentId": "INV1", "inventoryOnHand": 5.0, "status": "Quarantine"}
        ).status
        == "Quarantine"
    )
    assert (
        Lot.model_validate({"parentId": "INV1", "inventoryOnHand": 5.0, "status": "active"}).status
        is LotStatus.ACTIVE
    )


def test_state_acl_priority_and_user_class_fields_accept_unknown_values():
    """State, ACL, priority, security_class, and user_class response fields tolerate new values."""
    assert ACL.model_validate({"id": "USR1", "fgc": "Auditor"}).fgc == "Auditor"
    assert (
        ACL.model_validate({"id": "USR1", "fgc": "ProjectEditor"}).fgc
        is AccessControlLevel.PROJECT_EDITOR
    )

    assert (
        WorkerJob.model_validate(
            {
                "jobType": "importCSV",
                "metadata": {},
                "status": "queued",
                "state": "retrying",
            }
        ).state
        == "retrying"
    )
    assert (
        WorkerJob.model_validate(
            {
                "jobType": "importCSV",
                "metadata": {},
                "status": "active",
                "state": "inProgress",
            }
        ).state
        is WorkerJobState.IN_PROGRESS
    )

    assert (
        DesignModelConfig.model_validate({"name": "cfg", "state": "archived"}).state == "archived"
    )
    assert (
        DesignModelConfig.model_validate({"name": "cfg", "state": "draft"}).state
        is DesignModelConfigState.DRAFT
    )
    assert DesignSpace.model_validate({"name": "sp", "state": "archived"}).state == "archived"
    assert (
        DesignSpace.model_validate({"name": "sp", "state": "published"}).state
        is DesignSpaceState.PUBLISHED
    )
    assert (
        DocumentVersion.model_validate({"id": "DOC1", "state": "awaiting_signature"}).state
        == "awaiting_signature"
    )
    assert (
        DocumentVersion.model_validate({"id": "DOC1", "state": "published"}).state
        is DocumentState.PUBLISHED
    )
    assert (
        SmartDataset.model_validate({"name": "sd", "buildState": "paused"}).build_state == "paused"
    )
    assert (
        SmartDataset.model_validate({"name": "sd", "buildState": "ready"}).build_state
        is SmartDatasetBuildState.READY
    )

    insight = BTInsight.model_validate(
        {
            "name": "i",
            "category": BTInsightCategory.OPTIMIZER,
            "state": "Archiving",
        }
    )
    assert insight.state == "Archiving"
    assert (
        BTInsight.model_validate(
            {
                "name": "i",
                "category": BTInsightCategory.OPTIMIZER,
                "state": "Complete",
            }
        ).state
        is BTInsightState.COMPLETE
    )

    model = BTModel.model_validate(
        {"name": "m", "category": BTModelSessionCategory.USER_MODEL, "state": "Validating"}
    )
    assert model.state == "Validating"
    assert (
        BTModel.model_validate(
            {"name": "m", "category": BTModelSessionCategory.USER_MODEL, "state": "Complete"}
        ).state
        is BTModelState.COMPLETE
    )

    task = PropertyTask.model_validate(
        {"name": "t", "priority": "Urgent", "class": "internal", "state": "Blocked"}
    )
    assert task.priority == "Urgent"
    assert task.security_class == "internal"
    assert task.state == "Blocked"
    known_task = PropertyTask.model_validate(
        {"name": "t", "priority": "High", "state": "In Progress"}
    )
    assert known_task.priority is TaskPriority.HIGH
    assert known_task.state is TaskState.IN_PROGRESS

    user = User.model_validate({"name": "u", "email": "u@example.com", "userClass": "auditor"})
    assert user.user_class == "auditor"
    assert (
        User.model_validate(
            {"name": "u", "email": "u@example.com", "userClass": "admin"}
        ).user_class
        is UserClass.ADMIN
    )

    pg = ParameterGroup.model_validate({"name": "pg", "class": "custom"})
    assert pg.security_class == "custom"
