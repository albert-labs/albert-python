import re
import uuid
from typing import Annotated

from pydantic import AfterValidator

_ALBERT_PREFIXES = {
    "AttributeId": "ATR",
    "AttachmentId": "ATT",
    "BlockId": "BLK",
    "BTInsightId": "INS",
    "BTDatasetId": "DST",
    "BTModelId": "MDL",
    "BTModelSessionId": "MDS",
    "CasId": "CAS",
    "CompanyId": "COM",
    "CustomFieldId": "CTF",
    "CustomTemplateId": "CTP",
    "DataColumnId": "DAC",
    "DataTemplateId": "DAT",
    "DesignCandidateId": "DCN",
    "DesignCandidateSetId": "DCS",
    "DesignModelConfigId": "DMC",
    "DesignModelEvaluationId": "DME",
    "DesignRunId": "DSR",
    "DesignSpaceId": "DSP",
    "DocumentId": "DOC",
    "EntityTypeId": "ETT",
    "InventoryId": "INV",
    "LabelId": "LBL",
    "LabelTemplateId": "TMP",
    "LinkId": "LNK",
    "LotId": "LOT",
    "NotebookId": "NTB",
    "ParameterGroupId": "PRG",
    "ParameterId": "PRM",
    "ProjectId": "PRO",
    "PropertyDataId": "PTD",
    "ReportId": "REP",
    "RowId": "ROW",
    "RuleId": "RUL",
    "SynthesisId": "SYN",
    "TagId": "TAG",
    "SmartDatasetId": "SDT",
    "TargetId": "TAR",
    "TaskId": "TAS",
    "StorageLocationId": "STL",
    "UnitId": "UNI",
    "TeamId": "TEM",
    "UserId": "USR",
    "ViewId": "VEW",
    "WorksheetId": "WKS",
    "WorkflowId": "WFL",
    # Search Specific Ids
    "SearchInventoryId": "INV",
    "SearchProjectId": "PRO",
}


def _validate_coded_id(id: str, id_type: str) -> str:
    """Common validation for all ID types."""
    if not id:
        raise ValueError(f"{id_type} cannot be empty")
    if id.isdigit():
        raise ValueError(
            f"{id_type} requires a type code e.g. 'A' for raw materials as in 'A1425'"
        )
    return id


def _is_valid_albert_prefix(id: str) -> bool:
    """Check if the id starts with a valid Albert prefix."""
    return any(id.upper().startswith(prefix) for prefix in _ALBERT_PREFIXES.values())


def _is_uuid(id: str) -> bool:
    try:
        uuid.UUID(id)
    except ValueError:
        return False
    return True


def _ensure_uuid_or_albert_id(id: str, id_type: str, *, prefix: str | None = None) -> str:
    """Accept a UUID unchanged, otherwise apply the prefixed Albert ID rules.

    Albert-managed records use a bare UUID; tenant-created records carry the prefix
    (for example ``UNI...``). Only the prefix is normalized to upper case; the
    remainder is preserved so UUID hex digits keep their case.
    """
    if not id:
        raise ValueError(f"{id_type} cannot be empty")
    if _is_uuid(id):
        return id
    prefix = prefix or _ALBERT_PREFIXES[id_type]
    if id[: len(prefix)].upper() == prefix and _is_uuid(id[len(prefix) :]):
        return prefix + id[len(prefix) :]
    return _ensure_albert_id(id, id_type, prefix=prefix)


def _ensure_albert_id(id: str, id_type: str, *, prefix: str | None = None) -> str:
    """Generic function to ensure Albert IDs follow the correct pattern.

    Args:
        id: The ID to validate and format
        id_type: The type name for more helpful error messages
        prefix: An optional prefix override for an ID type outside the shared registry
    """
    if not id:
        raise ValueError(f"{id_type} cannot be empty")

    prefix = prefix or _ALBERT_PREFIXES[id_type]

    # Check if already has correct prefix
    if id.upper().startswith(prefix):
        return id.upper()

    # Check if has different Albert prefix
    if _is_valid_albert_prefix(id):
        raise ValueError(f"{id_type} {id} has invalid prefix. Expected: {prefix}")

    return f"{prefix}{id.upper()}"


def ensure_attribute_id(id: str) -> str:
    return _ensure_albert_id(id, "AttributeId")


AttributeId = Annotated[str, AfterValidator(ensure_attribute_id)]


def ensure_attachment_id(id: str) -> str:
    return _ensure_albert_id(id, "AttachmentId")


AttachmentId = Annotated[str, AfterValidator(ensure_attachment_id)]


def ensure_block_id(id: str) -> str:
    return _ensure_albert_id(id, "BlockId")


BlockId = Annotated[str, AfterValidator(ensure_block_id)]


def ensure_btinsight_id(id: str) -> str:
    return _ensure_albert_id(id, "BTInsightId")


BTInsightId = Annotated[str, AfterValidator(ensure_btinsight_id)]


def ensure_btdataset_id(id: str) -> str:
    return _ensure_albert_id(id, "BTDatasetId")


BTDatasetId = Annotated[str, AfterValidator(ensure_btdataset_id)]


def ensure_btmodel_id(id: str) -> str:
    return _ensure_albert_id(id, "BTModelId")


BTModelId = Annotated[str, AfterValidator(ensure_btmodel_id)]


def ensure_btmodel_session_id(id: str) -> str:
    return _ensure_albert_id(id, "BTModelSessionId")


BTModelSessionId = Annotated[str, AfterValidator(ensure_btmodel_session_id)]


def ensure_inventory_id(id: str) -> str:
    id = _validate_coded_id(id, "InventoryId")
    return _ensure_albert_id(id, "InventoryId")


InventoryId = Annotated[str, AfterValidator(ensure_inventory_id)]


# NOTE: Search endpoints follow a different prefix requirement
# for certain fields. this one is for inventory IDs that are passed in
# as a filter.
def ensure_search_inventory_id(id: str) -> str:
    id = _validate_coded_id(id, "SearchInventoryId")
    if id.upper().startswith("INV"):
        id = id[3:]  # Remove INV prefix
    return id


SearchInventoryId = Annotated[str, AfterValidator(ensure_search_inventory_id)]


_ROW_CHAIN_RE = re.compile(r"^ROW\d+(?:XROW\d+)*$")


def ensure_interval_id(id: str) -> str:
    if not id:
        raise ValueError("IntervalId cannot be empty")

    if id.lower() == "default":
        return "default"

    # ROW chains and WFL ids follow Albert ID uppercasing.
    upper = id.upper()
    if _ROW_CHAIN_RE.fullmatch(upper) or upper.startswith("WFL"):
        return upper

    # Any other form (a case-sensitive barcode, or a form Albert adds later) is passed
    # through unchanged, not rejected. Albert owns the format of interval IDs, and this
    # type also reads workflows, so rejecting an unknown form would break reads.
    return id


IntervalId = Annotated[str, AfterValidator(ensure_interval_id)]


def ensure_parameter_id(id: str) -> str:
    return _ensure_albert_id(id, "ParameterId")


ParameterId = Annotated[str, AfterValidator(ensure_parameter_id)]


def ensure_paramter_group_id(id: str) -> str:
    if id and id.upper().startswith("PG"):
        id = f"PRG{id[2:]}"  # Replace PG with PRG
    return _ensure_albert_id(id, "ParameterGroupId")


ParameterGroupId = Annotated[str, AfterValidator(ensure_paramter_group_id)]


def ensure_cas_id(id: str) -> str:
    return _ensure_albert_id(id, "CasId")


CasId = Annotated[str, AfterValidator(ensure_cas_id)]


def ensure_company_id(id: str) -> str:
    return _ensure_albert_id(id, "CompanyId")


CompanyId = Annotated[str, AfterValidator(ensure_company_id)]


def ensure_custom_field_id(id: str) -> str:
    return _ensure_albert_id(id, "CustomFieldId")


CustomFieldId = Annotated[str, AfterValidator(ensure_custom_field_id)]


def ensure_custom_template_id(id: str) -> str:
    return _ensure_albert_id(id, "CustomTemplateId")


CustomTemplateId = Annotated[str, AfterValidator(ensure_custom_template_id)]


def ensure_rule_id(id: str) -> str:
    return _ensure_albert_id(id, "RuleId")


RuleId = Annotated[str, AfterValidator(ensure_rule_id)]


def ensure_entity_type_id(id: str) -> str:
    return _ensure_albert_id(id, "EntityTypeId")


EntityTypeId = Annotated[str, AfterValidator(ensure_entity_type_id)]


def ensure_data_column_id(id: str) -> str:
    return _ensure_albert_id(id, "DataColumnId")


DataColumnId = Annotated[str, AfterValidator(ensure_data_column_id)]


def ensure_document_id(id: str) -> str:
    return _ensure_albert_id(id, "DocumentId")


DocumentId = Annotated[str, AfterValidator(ensure_document_id)]


def ensure_datatemplate_id(id: str) -> str:
    if id and id.upper().startswith("DT"):
        id = f"DAT{id[2:]}"  # Replace DT with DAT
    return _ensure_albert_id(id, "DataTemplateId")


DataTemplateId = Annotated[str, AfterValidator(ensure_datatemplate_id)]


def ensure_propertydata_id(id: str) -> str:
    return _ensure_albert_id(id, "PropertyDataId")


PropertyDataId = Annotated[str, AfterValidator(ensure_propertydata_id)]


# A bare uuid, which a candidate id follows with ``-<n>``.
_BARE_UUID = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(-\d+)?", re.IGNORECASE
)


def _ensure_uuid_albert_id(id: str, id_type: str) -> str:
    """Prefix a uuid-based Albert ID, keeping the rest of it exactly as given.

    These IDs are the prefix plus a lowercase uuid, and lookups are case-sensitive, so only
    the prefix is normalized. A bare uuid is prefixed even when it happens to start with
    another entity's prefix (``dac...``); any other ID with another entity's prefix is
    rejected.
    """
    prefix = _ALBERT_PREFIXES[id_type]
    if id and _BARE_UUID.fullmatch(id):
        return f"{prefix}{id}"
    _ensure_albert_id(id, id_type)
    if id[: len(prefix)].upper() == prefix:
        return f"{prefix}{id[len(prefix) :]}"
    return f"{prefix}{id}"


def ensure_design_space_id(id: str) -> str:
    return _ensure_uuid_albert_id(id, "DesignSpaceId")


DesignSpaceId = Annotated[str, AfterValidator(ensure_design_space_id)]


def ensure_design_model_config_id(id: str) -> str:
    return _ensure_uuid_albert_id(id, "DesignModelConfigId")


DesignModelConfigId = Annotated[str, AfterValidator(ensure_design_model_config_id)]


def ensure_design_model_evaluation_id(id: str) -> str:
    return _ensure_uuid_albert_id(id, "DesignModelEvaluationId")


DesignModelEvaluationId = Annotated[str, AfterValidator(ensure_design_model_evaluation_id)]


def ensure_design_run_id(id: str) -> str:
    return _ensure_uuid_albert_id(id, "DesignRunId")


DesignRunId = Annotated[str, AfterValidator(ensure_design_run_id)]


def ensure_design_candidate_set_id(id: str) -> str:
    return _ensure_uuid_albert_id(id, "DesignCandidateSetId")


DesignCandidateSetId = Annotated[str, AfterValidator(ensure_design_candidate_set_id)]


def ensure_design_candidate_id(id: str) -> str:
    return _ensure_uuid_albert_id(id, "DesignCandidateId")


DesignCandidateId = Annotated[str, AfterValidator(ensure_design_candidate_id)]


def ensure_task_id(id: str) -> str:
    return _ensure_albert_id(id, "TaskId")


TaskId = Annotated[str, AfterValidator(ensure_task_id)]


def ensure_project_id(id: str) -> str:
    return _ensure_albert_id(id, "ProjectId")


ProjectId = Annotated[str, AfterValidator(ensure_project_id)]


def ensure_project_search_id(id: str) -> str:
    id = _validate_coded_id(id, "ProjectSearchId")
    if id.upper().startswith("PRO"):
        id = id[3:]  # Remove PRO prefix
    return id


SearchProjectId = Annotated[str, AfterValidator(ensure_project_search_id)]


def ensure_label_id(id: str) -> str:
    return _ensure_albert_id(id, "LabelId")


LabelId = Annotated[str, AfterValidator(ensure_label_id)]


def ensure_label_template_id(id: str) -> str:
    return _ensure_albert_id(id, "LabelTemplateId")


LabelTemplateId = Annotated[str, AfterValidator(ensure_label_template_id)]


def ensure_link_id(id: str) -> str:
    return _ensure_albert_id(id, "LinkId")


LinkId = Annotated[str, AfterValidator(ensure_link_id)]


_LOT_DISPLAY_ID_RE = re.compile(r"^(B?)(\d+)-(\d+)$", re.IGNORECASE)


def ensure_lot_id(id: str) -> str:
    if id:
        match = _LOT_DISPLAY_ID_RE.match(id.strip())
        if match:
            batch_prefix, _, lot_num = match.groups()
            return f"LOT{batch_prefix.upper()}{lot_num}"
    return _ensure_albert_id(id, "LotId")


LotId = Annotated[str, AfterValidator(ensure_lot_id)]


def ensure_notebook_id(id: str) -> str:
    return _ensure_albert_id(id, "NotebookId")


NotebookId = Annotated[str, AfterValidator(ensure_notebook_id)]


def ensure_synthesis_id(id: str) -> str:
    return _ensure_albert_id(id, "SynthesisId")


SynthesisId = Annotated[str, AfterValidator(ensure_synthesis_id)]


def ensure_storage_location_id(id: str) -> str:
    return _ensure_albert_id(id, "StorageLocationId")


StorageLocationId = Annotated[str, AfterValidator(ensure_storage_location_id)]


def ensure_tag_id(id: str) -> str:
    return _ensure_albert_id(id, "TagId")


TagId = Annotated[str, AfterValidator(ensure_tag_id)]


def ensure_team_id(id: str) -> str:
    return _ensure_albert_id(id, "TeamId")


TeamId = Annotated[str, AfterValidator(ensure_team_id)]


def ensure_worksheet_id(id: str) -> str:
    return _ensure_albert_id(id, "WorksheetId")


WorksheetId = Annotated[str, AfterValidator(ensure_worksheet_id)]


def ensure_user_id(id: str) -> str:
    return _ensure_albert_id(id, "UserId")


UserId = Annotated[str, AfterValidator(ensure_user_id)]


def ensure_view_id(id: str) -> str:
    return _ensure_albert_id(id, "ViewId")


ViewId = Annotated[str, AfterValidator(ensure_view_id)]


_UNI_NUMERIC_ID_RE = re.compile(r"^uni\d+$", re.IGNORECASE)
_ALBERT_PREFIX_HEADS = frozenset(_ALBERT_PREFIXES.values())


def ensure_unit_id(id: str) -> str:
    # Units use UNI + digits or UNI + case-sensitive UUID; only the numeric uni-prefix form is fully uppercased.
    if not id:
        raise ValueError("UnitId cannot be empty")
    prefix = _ALBERT_PREFIXES["UnitId"]
    if _UNI_NUMERIC_ID_RE.match(id):
        return id.upper()
    head = id[:3].upper() if len(id) >= 3 else ""
    if head == prefix:
        return prefix + id[3:]
    if head in _ALBERT_PREFIX_HEADS:
        raise ValueError(f"UnitId {id} has invalid prefix. Expected: {prefix}")
    if id.isdigit():
        return f"{prefix}{id}"
    return id


UnitId = Annotated[str, AfterValidator(ensure_unit_id)]


def ensure_unit_v4_id(id: str) -> str:
    if id[:3].upper() == "UNF":
        raise ValueError(f"UnitId {id} has invalid prefix. Expected: UNI")
    return _ensure_uuid_or_albert_id(id, "UnitId")


UnitV4Id = Annotated[str, AfterValidator(ensure_unit_v4_id)]
"""A v4 unit ID: a UUID or a ``UNI...`` ID. Bare non-UUID IDs are prefixed."""


def ensure_unit_family_id(id: str) -> str:
    return _ensure_albert_id(id, "UnitFamilyId", prefix="UNF")


UnitFamilyId = Annotated[str, AfterValidator(ensure_unit_family_id)]


def ensure_unit_family_v4_id(id: str) -> str:
    return _ensure_uuid_or_albert_id(id, "UnitFamilyId", prefix="UNF")


UnitFamilyV4Id = Annotated[str, AfterValidator(ensure_unit_family_v4_id)]
"""A v4 unit family ID: a UUID or a ``UNF...`` ID. Bare non-UUID IDs are prefixed."""


def ensure_workflow_id(id: str) -> str:
    return _ensure_albert_id(id, "WorkflowId")


WorkflowId = Annotated[str, AfterValidator(ensure_workflow_id)]


def ensure_row_id(id: str) -> str:
    return _ensure_albert_id(id, "RowId")


RowId = Annotated[str, AfterValidator(ensure_row_id)]


def ensure_report_id(id: str) -> str:
    # Fully qualified ids (``ALB#REP14``) carry a tenant qualifier. Strip it
    # before prefix normalization, as the report collections do for type ids.
    if id:
        id = id.rsplit("#", 1)[-1]
    return _ensure_albert_id(id, "ReportId")


ReportId = Annotated[str, AfterValidator(ensure_report_id)]


def ensure_smart_dataset_id(id: str) -> str:
    return _ensure_albert_id(id, "SmartDatasetId")


SmartDatasetId = Annotated[str, AfterValidator(ensure_smart_dataset_id)]


def ensure_target_id(id: str) -> str:
    return _ensure_albert_id(id, "TargetId")


TargetId = Annotated[str, AfterValidator(ensure_target_id)]


def remove_id_prefix(id: str, id_type: str) -> str:
    """Return the identifier with its expected prefix removed (if present)."""
    if not id:
        raise ValueError(f"{id_type} cannot be empty")

    prefix = _ALBERT_PREFIXES[id_type]
    id_upper = id.upper()

    if id_upper.startswith(prefix):
        return id_upper[len(prefix) :]

    if _is_valid_albert_prefix(id_upper):
        raise ValueError(f"{id_type} {id} has invalid prefix. Expected: {prefix}")

    return id_upper
