import abc
from datetime import date
from decimal import Decimal
from typing import List, Literal, Optional, Tuple, Union

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from werk24.models.thermal_cut_quality import (  # noqa: F401  ThermalCutQuality stays importable here
    ThermalCutQuality,
    ThermalCutQualityType,
)

from .enums import (
    CenterHoleRequirement,
    CertificationType,
    CoordinateSpace,
    CurvatureType,
    DepthType,
    FastenerType,
    GDnTAssociatedFeature,
    GDnTCharacteristic,
    GDnTDerivedFeature,
    GDnTMaterialCondition,
    GDnTReferenceAssociation,
    GDnTReferenceParameter,
    GDnTState,
    GeneralTolerancesPrinciple,
    GeneralTolerancesStandard,
    InspectionCriticality,
    GeometryType,
    IdentifierPeriod,
    IdentifierStakeholder,
    IdentifierType,
    Language,
    MaterialCategory1,
    MaterialCategory2,
    MaterialCategory3,
    MaterialOrigin,
    NoteType,
    PageType,
    PrimaryProcessType,
    ProjectionMethodType,
    RedactionZoneType,
    RetainingRingSide,
    SplineSide,
    RoughnessAcceptanceCriterion,
    RoughnessConditionType,
    RoughnessDirectionOfLay,
    RoughnessFilterType,
    RoughnessMaterialRemovalType,
    RoughnessParameter,
    RoughnessStandard,
    SizeType,
    ThreadHandedness,
    ThreadType,
    UndercutType,
    UnitSystemType,
    VolumeEstimateType,
)


class Confidence(BaseModel):
    """
    Represents a confidence score for a feature or measurement.
    """

    score: Decimal = Field(
        ...,
        description=(
            "The confidence score of the reading, from 0.0 to 1.0. On "
            "dimensions, bores, chamfers, threads, radii, roughness and GD&T "
            "frames, a reading with nothing to doubt scores 1.0, and 0.8 or "
            "above is a reasonable reading. Below 0.8, at least one concrete "
            "reason to doubt it was found, such as a tolerance that is on the "
            "drawing but could not be read, or a value that no standard series "
            "contains, and the reading is worth checking. Scores on other "
            "objects, such as notes, do not follow this scale yet."
        ),
        examples=[Decimal("0.95")],
    )


class Quantity(BaseModel):
    """
    Represents a Physical Quantity with a value and a unit.
    """

    value: Decimal = Field(
        ...,
        description="The value of the quantity.",
        examples=[Decimal("10.5")],
        allow_inf_nan=True,  # Allowing inf for "R PLANE"
    )
    unit: str = Field(
        ...,
        description="The unit of the quantity.",
        examples=["mm"],
    )


class Reference(BaseModel):
    """
    Base model that allows refering to a specific object by its reference_id.
    """

    reference_id: int = Field(
        ...,
        description="Reference ID to identify the object.",
        examples=[12345],
    )


class Weight(Quantity, Reference):
    """
    Represents a weight value with a unit.
    """

    pass


class Entry(Reference):
    """
    Represents an entry in a list or table.
    """

    language: Optional[Language] = Field(
        None,
        description="The language of the identifier, if known.",
        examples=[Language.ENG, Language.DEU],
    )

    value: str = Field(
        ...,
        description="The value of the identifier. Must be a non-empty string.",
        examples=["12345-ABC"],
    )


class Identifier(Entry):
    """
    Represents an identifier (such as the drawing number) used for distinguishing elements in a drawing.
    """

    identifier_type: IdentifierType = Field(
        ..., description="The type of identifier, such as part ID or drawing ID."
    )

    stakeholder: Optional[IdentifierStakeholder] = Field(
        None,
        description="The associated stakeholder, if known.",
        examples=[IdentifierStakeholder.SUPPLIER, IdentifierStakeholder.OWNER],
    )

    period: Optional[IdentifierPeriod] = Field(
        None,
        description="The associated period, if known.",
        examples=[IdentifierPeriod.PREVIOUS, IdentifierPeriod.CURRENT],
    )


class GeneralToleranceTableRow(BaseModel):
    """An explicitly printed linear tolerance rule, in the stated length unit.

    A rule applies either to a decimal-place count or to a nominal-size range.
    Range bounds are lower-exclusive and upper-inclusive; None is unbounded.
    These rows do not represent angular, fractional or feature-specific rules;
    those remain available in the verbatim tolerance note.
    """

    decimal_places: Optional[int] = Field(default=None, ge=0)
    nominal_min: Optional[Decimal] = None
    nominal_max: Optional[Decimal] = None
    deviation_min: Decimal
    deviation_max: Decimal
    unit: str = Field(pattern=r"^(mm|inch)$", description="Length unit: mm or inch.")


class GeneralTolerances(Reference):
    """
    Model representing general tolerances for a part or drawing.

    General tolerances are applied to dimensions where specific tolerances are not explicitly defined.
    These tolerances are governed by recognized standards and principles.
    """

    tolerance_standard: GeneralTolerancesStandard = Field(
        ...,
        description="The standard used for general tolerance definitions, e.g., DIN 7168 or ISO 2768.",
        examples=[GeneralTolerancesStandard.ISO_2768],
    )

    tolerance_class: Optional[str] = Field(
        ...,
        description="The tolerance class or grade, defined as a short string such as 'm', 'f', or 'c'.",
        examples=["m"],
    )

    principle: Optional[GeneralTolerancesPrinciple] = Field(
        ...,
        description="The principle governing the tolerance application, such as independence or envelope.",
        examples=[GeneralTolerancesPrinciple.INDEPENDENCE],
    )

    tolerance_note: Optional[str] = Field(
        default=None,
        description="Printed general tolerance note/table, including units, ranges "
        "and deviations. May contain rules that are not represented in tolerance_table.",
    )
    tolerance_table: List[GeneralToleranceTableRow] = Field(
        default_factory=list,
        description="Explicit linear tolerance rules extracted from the note. "
        "Empty when the note cannot be represented as a single linear scheme.",
    )


class Balloon(Reference):
    """
    Represents a balloon annotation in a drawing or part diagram.
    """

    center: Tuple[int, int] = Field(
        ...,
        description="The (x, y) coordinates of the balloon's center on the diagram.",
        examples=[(150, 200)],
    )


class Feature(Reference):
    """
    Represents a design or manufacturing cue with descriptive information and metadata.
    """

    label: str = Field(
        ...,
        description="A short description of the feature in a human-readable format.",
    )

    confidence: Optional[Confidence] = Field(
        ...,
        description="Confidence in the feature extraction or interpretation.",
    )


class Tolerance(BaseModel):
    """
    Represents a tolerance specification for a part or feature.
    """

    tolerance_grade: Optional[str] = Field(
        None,
        description="The grade of tolerance, such as 'IT7' for an 'H7' fit. Calcuated if not specified.",
        examples=["IT7"],
    )

    deviation_lower: Optional[Decimal] = Field(
        None,
        description="The lower deviation limit in the specified unit. Use None if unspecified.",
        examples=[Decimal("-0.05")],
    )

    deviation_upper: Optional[Decimal] = Field(
        None,
        description="The upper deviation limit in the specified unit. Use None if unspecified.",
        examples=[Decimal("0.05")],
    )

    fit: Optional[str] = Field(
        None,
        description="The fit specification, such as 'H7'. Optional if not applicable.",
        examples=["H7"],
    )

    is_theoretically_exact: bool = Field(
        False,
        description="Whether the tolerance is theoretically exact (e.g., basic dimensions).",
    )

    is_reference: bool = Field(
        False,
        description="Whether the tolerance serves as a reference dimension.",
    )

    is_general_tolerance: bool = Field(
        False,
        description="Whether the general tolerance was applied to this dimension.",
    )

    is_approximation: bool = Field(
        False,
        description="Whether the tolerance is an approximation (e.g., 'approx. 5').",
    )


class Size(Quantity):
    """
    Represents a size definition for a part or feature in an engineering context.
    """

    size_type: SizeType = Field(
        ...,
        description="The type of size (e.g., diameter, linear, angular).",
        examples=[SizeType.DIAMETER],
    )

    tolerance: Optional[Tolerance] = Field(
        None,
        description="The tolerance specifications associated with the size.",
        examples=[
            Tolerance(
                fit="H7",
                deviation_lower=Decimal("-0.05"),
                deviation_upper=Decimal("0.05"),
                tolerance_grade="IT7",
            )
        ],
    )


class Depth(BaseModel):
    """
    Represents the depth of a feature, such as a hole or bore.
    """

    depth_type: DepthType
    size: Optional[Size]


class Inspection(BaseModel):
    """
    Marks a feature for inspection.

    A drawing marks a callout, a dimension or a feature control frame, for
    inspection by drawing an inspection frame around it: a stadium-shaped frame
    with rounded ends, sometimes split into fields that carry a criticality
    before the callout and an inspection rate after it (e.g.,
    ``CTF | 25 ±0.1 | 100%``).
    """

    criticality: Optional[InspectionCriticality] = Field(
        None,
        description="The criticality given in the inspection frame, if any.",
        examples=[InspectionCriticality.CRITICAL_TO_FUNCTION],
    )
    rate: Optional[Decimal] = Field(
        None,
        ge=0,
        le=100,
        description=(
            "The inspection rate as a percentage, e.g., Decimal('100') for "
            "every part. None when the frame gives no rate."
        ),
        examples=[Decimal("100")],
    )


class Dimension(Feature):
    """
    Represents a measurement cue in an engineering or technical drawing.
    """

    quantity: int = Field(
        ...,
        ge=0,
        description="The quantity or value associated with the measurement, must be non-negative.",
        examples=[10],
    )

    size: Size = Field(
        ...,
        description="Details about the size, including type, nominal value, tolerance, and unit.",
    )
    inspection: Optional[Inspection] = Field(
        None,
        description=(
            "Set when the dimension is drawn inside an inspection frame. None for "
            "a dimension that is not marked for inspection."
        ),
    )


class ThreadSpacing(BaseModel):
    """
    Represents the spacing of a thread, defining the distance between thread crests.
    """

    pitch_in_mm: Decimal = Field(
        ...,
        description="The pitch of the thread, defining the distance between thread crests.",
    )

    threads_per_inch: Decimal = Field(
        ...,
        ge=0,
        description="The number of threads per inch (TPI) for imperial threads. Must be non-negative.",
        examples=[Decimal("20")],
    )


class Thread(Feature):
    """
    Represents a generic threaded feature in an engineering or technical drawing.
    """

    quantity: Decimal = Field(
        ...,
        ge=0,
        description="The number of threads or instances. Must be non-negative.",
        examples=[Decimal("1")],
    )

    diameter: Size = Field(
        ...,
        description="The diameter of the thread, including nominal size and tolerances.",
    )

    spacing: Optional[ThreadSpacing] = Field(
        ...,
        description="The spacing of the thread, defining the distance between thread crests.",
    )

    handedness: ThreadHandedness = Field(
        ..., description="The direction of the thread, such as LEFT or RIGHT."
    )

    depth: Optional[Depth] = Field(
        default=None,
        description="The length of the threaded feature, including nominal size and tolerances.",
    )


class ThreadISOMetric(Thread):
    """
    Represents an ISO Metric thread.
    """

    thread_type: Literal[ThreadType.ISO_METRIC] = ThreadType.ISO_METRIC
    female_major_diameter_tolerance: Optional[Tolerance] = Field(
        None,
        description="Tolerance for the major diameter of female threads.",
    )
    female_pitch_diameter_tolerance: Optional[Tolerance] = Field(
        None,
        description="Tolerance for the pitch diameter of female threads.",
    )
    male_major_diameter_tolerance: Optional[Tolerance] = Field(
        None,
        description="Tolerance for the major diameter of male threads.",
    )
    male_pitch_diameter_tolerance: Optional[Tolerance] = Field(
        None, description="Tolerance for the pitch diameter of male threads."
    )


class ThreadSM(Thread):
    """
    Represents a screw machine (SM) thread.
    """

    thread_type: Literal[ThreadType.SM] = ThreadType.SM
    sm_size: Decimal = Field(..., description="The size of the SM thread.")


class ThreadUTS(Thread):
    """
    Represents a Unified Thread Standard (UTS) thread.
    """

    thread_type: Literal[ThreadType.UTS] = ThreadType.UTS
    uts_size: str = Field(
        ...,
        description="The nominal size of the UTS thread.",
        examples=["1/4", "1/2"],
    )
    uts_series: str = Field(
        ...,
        description="The series designation of the UTS thread.",
        examples=["UNC", "UNF"],
    )
    uts_tolerance_class: str = Field(
        ...,
        description="The tolerance class for the UTS thread.",
        examples=["2A", "3B"],
    )


class ThreadACME(Thread):
    """
    Represents an ACME thread.
    """

    thread_type: Literal[ThreadType.ACME] = ThreadType.ACME
    acme_size: str = Field(
        ...,
        description="The nominal size of the ACME thread.",
        examples=["1/4", "1/2"],
    )
    acme_series: str = Field(
        ...,
        description="The series designation of the ACME thread.",
        examples=["ACME", "STUB ACME"],
    )


class ThreadNPT(Thread):
    """American National Standard Pipe Thread standards,
    often called National Pipe Thread (NPT) standards.
    """

    thread_type: Literal[ThreadType.NPT] = ThreadType.NPT
    npt_size: str = Field(
        ...,
        description="The nominal size of the NPT thread.",
    )
    npt_series: str = Field(
        ...,
        description="The series designation of the NPT thread.",
        examples=["NPT", "NPS"],
    )


class ThreadWhitworth(Thread):
    """
    Represents a Whitworth thread.
    """

    thread_type: Literal[ThreadType.WHITWORTH] = ThreadType.WHITWORTH
    whitworth_size: Decimal = Field(
        ...,
        description="The nominal size of the Whitworth thread.",
    )
    whitworth_tolerance_class: Optional[str] = Field(
        None,
        description="The tolerance class for the Whitworth thread.",
    )


class ThreadKnuckle(Thread):
    """
    Represents a Knuckle thread.
    """

    thread_type: Literal[ThreadType.KNUCKLE] = ThreadType.KNUCKLE
    knuckle_size: str = Field(
        ...,
        description="The nominal size of the Knuckle thread.",
    )
    knuckle_series: str = Field(
        ...,
        description="The series designation of the Knuckle thread.",
    )
    knuckle_profile: Optional[str] = Field(
        None,
        description="The profile of the Knuckle thread.",
    )


ThreadUnion = Union[
    ThreadISOMetric,
    ThreadSM,
    ThreadUTS,
    ThreadACME,
    ThreadWhitworth,
    ThreadKnuckle,
    ThreadNPT,
]


class Chamfer(Feature):
    """
    Represents a chamfer feature in an engineering or technical drawing.
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of chamfers or instances. Must be at least 1.",
    )

    size: Size = Field(
        ...,
        description="The linear size of the chamfer, such as the width or depth.",
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("2"),
                tolerance=Tolerance(
                    tolerance_grade="IT7",
                    deviation_lower=Decimal("-0.1"),
                    deviation_upper=Decimal("0.1"),
                    fit=None,
                    is_theoretically_exact=False,
                    is_reference=False,
                    is_approximation=False,
                ),
                unit="millimeter",
            )
        ],
    )

    angle: Size = Field(
        ...,
        description="The angle of the chamfer, typically specified in degrees.",
        examples=[
            Size(
                size_type=SizeType.ANGULAR,
                value=Decimal("45"),
                tolerance=Tolerance(
                    tolerance_grade="IT8",
                    deviation_lower=Decimal("-0.5"),
                    deviation_upper=Decimal("0.5"),
                    fit=None,
                    is_theoretically_exact=False,
                    is_reference=False,
                    is_approximation=False,
                ),
                unit="degree",
            )
        ],
    )


class Counterbore(BaseModel):
    """
    Represents a counterbore feature in an engineering or technical drawing.
    """

    diameter: Size = Field(
        ...,
        description="The diameter of the counterbore.",
        examples=[
            Size(
                size_type=SizeType.DIAMETER,
                value=Decimal("10"),
                tolerance=Tolerance(
                    tolerance_grade="IT7",
                    deviation_lower=Decimal("-0.1"),
                    deviation_upper=Decimal("0.1"),
                    fit=None,
                    is_theoretically_exact=False,
                    is_reference=False,
                ),
                unit="millimeter",
            )
        ],
    )
    depth: Depth = Field(
        ...,
        description="The depth of the counterbore.",
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("5"),
                tolerance=Tolerance(
                    tolerance_grade="IT8",
                    deviation_lower=Decimal("-0.2"),
                    deviation_upper=Decimal("0.2"),
                    fit=None,
                    is_theoretically_exact=False,
                    is_reference=False,
                ),
                unit="millimeter",
            )
        ],
    )


class Countersink(BaseModel):
    """
    Represents a countersink feature in an engineering or technical drawing.
    """

    diameter: Size = Field(
        ...,
        description="The diameter of the countersink.",
        examples=[
            Size(
                size_type=SizeType.DIAMETER,
                value=Decimal("15"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    angle: Size = Field(
        ...,
        description="The angle of the countersink, typically in degrees.",
        examples=[
            Size(
                size_type=SizeType.ANGULAR,
                value=Decimal("90"),
                tolerance=None,
                unit="degree",
            )
        ],
    )


class Counterdrill(BaseModel):
    """
    Represents a counterdrill feature in an engineering or technical drawing.
    """

    diameter: Size = Field(
        ...,
        description="The diameter of the counterdrill.",
        examples=[
            Size(
                size_type=SizeType.DIAMETER,
                value=Decimal("8"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    depth: Depth = Field(
        ...,
        description="The depth of the counterdrill.",
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("20"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    angle: Optional[Size] = Field(
        ...,
        description="The angle of the counterdrill, typically in degrees.",
        examples=[
            Size(
                size_type=SizeType.ANGULAR,
                value=Decimal("118"),
                tolerance=None,
                unit="degree",
            )
        ],
    )


class Bore(Feature):
    """
    Represents a bore feature in an engineering or technical drawing.
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of bores or instances. Must be at least 1.",
        examples=[2],
    )
    counterbore: Optional[Counterbore] = Field(
        None, description="The counterbore feature, if present."
    )
    countersink: Optional[Countersink] = Field(
        None, description="The countersink feature, if present."
    )
    counterdrill: Optional[Counterdrill] = Field(
        None, description="The counterdrill feature, if present."
    )
    diameter: Size = Field(
        ...,
        description="The diameter of the bore.",
        examples=[
            Size(
                size_type=SizeType.DIAMETER,
                value=Decimal("10"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    depth: Optional[Depth] = Field(
        ...,
        description="The depth of the bore.",
        examples=[
            Depth(
                size=Size(
                    size_type=SizeType.LINEAR,
                    value=Decimal("50"),
                    tolerance=None,
                    unit="millimeter",
                ),
                depth_type=DepthType.SIZE,
            )
        ],
    )
    thread: Optional[Reference] = Field(
        None, description="Reference to the reference_id of the associated thread."
    )


class RoughnessWaviness(BaseModel):
    """
    Represents the waviness characteristics of a surface in terms of height and width.
    """

    height: Size = Field(
        ...,
        description="The height of the waviness, typically measured as the peak-to-valley distance.",
    )
    width: Size = Field(
        ...,
        description="The width of the waviness, representing the wavelength or distance between peaks.",
    )


class RoughnessEvaluationLength(BaseModel):
    """For sophisticated application, the sample needs
    to be taken over a longer distances. This is specified the
    either the sampling length in millimeter (ISO 3012:1974,
    ISO 3012:1978, ISO 3012:1992) or as multiple of the main lambda
    (ISO 3012:2002 and ISO 3012:2021).
    """

    length: Optional[Size]
    lambda_c_multiple: Optional[Decimal]


class RoughnessCondition(BaseModel):
    """
    Represents a condition for surface roughness specified on a technical drawing.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    condition_type: Optional[RoughnessConditionType] = Field(
        ...,
        description="Specifies whether the condition applies to the upper limit, lower limit, or average of the roughness.",
    )
    filter_type: Optional[RoughnessFilterType] = Field(
        ...,
        description="The filter used during roughness measurement (e.g., Gaussian, Spline).",
    )
    lambda_s: Optional[Size] = Field(
        None,
        description="The short wavelength cutoff for filtering, if specified.",
    )
    lambda_c: Optional[Size] = Field(
        None,
        description="The long wavelength cutoff for filtering, if specified.",
    )
    parameter: Optional[RoughnessParameter] = Field(
        ...,
        description="The roughness parameter being evaluated (e.g., Ra, Rz, Rt).",
    )
    evaluation_length: Optional[Quantity] = Field(
        None,
        description="Details of the evaluation length used for roughness measurement.",
    )
    acceptance_criterion: Optional[RoughnessAcceptanceCriterion] = Field(
        ...,
        description="Specifies the acceptance rule for the roughness condition (e.g., 16%-rule, maximum, mean).",
    )
    value: Optional[Size] = Field(
        ...,
        description="The target roughness value specified in the condition.",
    )
    roughness_grade: Optional[str] = Field(
        None,
        description="An optional roughness grade (e.g., N6, N7) associated with the condition.",
        examples=["N6"],
    )


class Roughness(Feature):
    """
    Represents the roughness specifications on a technical drawing.
    """

    standard: RoughnessStandard = Field(
        ...,
        description="The standard used for defining the roughness specifications (e.g., ISO 1302:1992, ASME Y14.36M-1996).",
    )
    machining_allowance: Optional[Size] = Field(
        None,
        description="Additional material allowance for machining, if specified.",
    )
    material_removal_type: RoughnessMaterialRemovalType = Field(
        ...,
        description="Indicates whether material removal is required, prohibited, or unspecified.",
    )
    applies_all_around: bool = Field(
        ...,
        description="Indicates whether the roughness applies uniformly to the entire surface.",
    )
    direction_of_lay: Optional[RoughnessDirectionOfLay] = Field(
        None,
        description="Specifies the lay direction of the surface texture, if defined (e.g., parallel, perpendicular).",
    )
    manufacturing_process: Optional[str] = Field(
        None,
        description="A description of the manufacturing process that affects surface roughness, if provided.",
    )
    thermal_cut_quality: Optional[ThermalCutQualityType] = Field(
        None,
        description=(
            "Structured cut-quality designation of a thermally cut edge, if"
            " present: ISO 9013, or DIN 2310 (the older German standard ISO 9013"
            " replaced); `standard` says which."
        ),
    )

    conditions: list[RoughnessCondition] = Field(
        ...,
        description="A list of roughness conditions specifying upper, lower, or average limits for different parameters.",
    )
    waviness: Optional[RoughnessWaviness] = Field(
        None,
        description="Waviness specifications for the surface, if applicable.",
    )


class SecondaryProcess(Feature):
    """
    Represents a manufacturing process with its type, category, and source.
    """

    process_category: List[str] = Field(
        ...,
        description="The category of the process based on DIN 8580, e.g., forming or coating.",
        examples=[["SEPARATION", "CUTTING", "WATERJET_CUTTING"]],
    )


class GDnTDatum(BaseModel):
    """
    Represents a GD&T datum definition.
    """

    label: str = Field(
        ...,
        description=(
            "Reference name of the datum. Examples: 'A', 'B', or composite names "
            "such as '(A-B-C-D)[CM]'."
        ),
    )


class GDnTExtend(Size):
    """
    Represents the extend of the GD&T Zone
    """

    quantity: int = Field(
        1,
        description="The number of extends",
        examples=[1],
    )
    angle: Optional[Decimal] = Field(
        None,
        description="The angle of the extend",
        examples=[Decimal("45")],
    )


class GDnTZone(BaseModel):
    """
    Representation of the GDT GD&T Value
    """

    value: Size = Field(
        ...,
        description="The value of the GD&T zone.",
    )
    extend: Optional[GDnTExtend] = Field(
        None,
        description="The extend of the GD&T zone.",
    )
    combination: Optional[str] = Field(
        None,
        description="The combination of the GD&T zone.",
    )
    offset: Optional[str] = Field(
        None,
        description="The offset of the GD&T zone.",
    )
    constraint: Optional[str] = Field(
        None,
        description="The constraint of the GD&T zone.",
    )


class GDnTFeature(BaseModel):
    """
    Represents the feature of the GD&T
    """

    filter: Optional[str] = Field(
        None,
        description="Filter for the feature",
    )
    associated_feature: Optional[GDnTAssociatedFeature] = Field(
        None,
        description="Associated feature for the GD&T",
    )
    derived_feature: Optional[GDnTDerivedFeature] = Field(
        None,
        description="Derived feature for the GD&T",
    )


class GDnTReference(BaseModel):
    """
    Represents a reference for a GD&T characteristic.
    """

    association: Optional[GDnTReferenceAssociation] = Field(
        None, description="Reference for associating elements in tolerance evaluation."
    )
    parameter: Optional[GDnTReferenceParameter] = Field(
        None,
        description="Parameter of the reference element (e.g., peak value, deviation span).",
    )


class GDnT(Feature):
    """
    Represents a GD&T (Geometric Dimensioning and Tolerancing) cue in a technical drawing.
    """

    characteristic: GDnTCharacteristic = Field(
        ...,
        description="The GD&T characteristic being controlled (e.g., flatness, circularity).",
    )
    zone: Optional[GDnTZone] = Field(
        ..., description="The tolerance zone defined for the characteristic."
    )
    feature: Optional[GDnTFeature] = Field(
        ..., description="The feature being controlled by the GD&T characteristic."
    )
    reference: Optional[GDnTReference] = Field(
        ..., description="The reference for the GD&T characteristic."
    )
    material_condition: Optional[GDnTMaterialCondition] = Field(
        None, description="Material condition (e.g., maximum material condition)."
    )
    state: Optional[GDnTState] = Field(
        None, description="State of the feature (e.g., free state)."
    )
    datums: list[GDnTDatum] = Field(
        default_factory=list,
        description="List of datums used as references for the GD&T characteristic.",
    )
    inspection: Optional[Inspection] = Field(
        None,
        description=(
            "Set when the feature control frame is drawn inside an inspection "
            "frame. None for a feature control frame that is not marked for "
            "inspection."
        ),
    )


class Geometry(BaseModel, abc.ABC):
    """
    Base class for representing geometric shapes.
    """

    geometry_type: GeometryType


class GeometryCuboid(Geometry):
    """
    Represents the geometry of a cuboid
    """

    geometry_type: Literal[GeometryType.CUBOID] = GeometryType.CUBOID

    width: Size = Field(
        ...,
        description="The width of the cuboid.",
    )
    height: Size = Field(
        ...,
        description="The height of the cuboid.",
    )
    depth: Size = Field(
        ...,
        description="The depth of the cuboid.",
    )


class GeometryCylinder(Geometry):
    """
    Represents the geometry of a plate-shaped material.
    """

    geometry_type: Literal[GeometryType.CYLINDER] = GeometryType.CYLINDER
    diameter: Size = Field(
        ...,
        description="The diameter of the cylinder.",
    )
    depth: Size = Field(
        ...,
        description="The depth of the cylinder.",
    )


class Material(BaseModel):
    """
    Represents a material definition with raw OCR text, standard name, designation, and
    """

    raw_ocr: str = Field(
        ...,
        description="Raw OCR text extracted from the drawing.",
    )
    standard: Optional[str] = Field(
        None,
        description="Standard that defines the standard.",
    )
    designation: str = Field(
        ...,
        description="Designation of the material following the spelling used in the standard.",
    )
    material_category: tuple[
        Optional[MaterialCategory1],
        Optional[MaterialCategory2],
        Optional[MaterialCategory3],
    ] = Field(
        ...,
        description="Hierarchical Material category.",
    )
    origin: Optional[MaterialOrigin] = Field(
        None,
        description=(
            "Where on the drawing this material was read: the title block, a "
            "canvas note, or a bill-of-material row. None when the reader "
            "could not attribute it. Two materials listed as alternatives can "
            "have different origins."
        ),
        examples=[MaterialOrigin.TITLE_BLOCK, MaterialOrigin.CANVAS_NOTE],
    )


class GripRange(BaseModel):
    """
    The grip range of a fastener that clamps the material it is set in, such
    as a blind rivet nut: the thinnest and the thickest material it can be
    set in (e.g. `0.5-3` for a material thickness of 0.5 mm to 3 mm).
    """

    minimum: Size = Field(
        ...,
        description="The thinnest material the fastener can be set in.",
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("0.5"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    maximum: Size = Field(
        ...,
        description="The thickest material the fastener can be set in.",
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("3"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )


class FastenerSpecification(BaseModel):
    """
    Describes a fastener: a press-in nut (e.g. `PEM CLS-M4-2`), a weld nut
    (e.g. `DIN 929 M12`), a weld stud (e.g. `M6x15`), a screw (e.g.
    `ISO 4762 M6x20`) and the like.

    The same description is used for a fastener callout on the drawing
    (`Fastener`) and for a row of the bill of material that lists the
    fastener (`BillOfMaterialRow.fastener`), so the two can be matched.
    """

    fastener_type: FastenerType = Field(
        ...,
        description="The kind of fastener, by how it is joined.",
        examples=[FastenerType.PRESS_IN_NUT],
    )
    designation: Optional[str] = Field(
        None,
        description=(
            "The designation of the fastener as written on the drawing, with "
            "spacing normalized (e.g. `PEM CLS-M4-2`, `DIN 929 M12`, "
            "`ISO 4762 M6x20`). None when the drawing names only the kind of "
            "fastener and its thread (e.g. `Einpressmutter M5`)."
        ),
        examples=["PEM CLS-M4-2"],
    )
    standard: Optional[str] = Field(
        None,
        description="The standard the fastener is specified by, if one is named.",
        examples=["DIN 929"],
    )
    manufacturer: Optional[str] = Field(
        None,
        description="The manufacturer, if the designation names one.",
        examples=["PEM"],
    )
    thread: Optional[ThreadUnion] = Field(
        None,
        description=(
            "The thread of one piece of the fastener (e.g. `M4` for "
            "`PEM CLS-M4-2`), if it has one. A pitch that is not written is "
            "the standard coarse pitch."
        ),
    )
    length: Optional[Size] = Field(
        None,
        description=(
            "The length of the fastener, if stated (e.g. `15` in a weld stud "
            "`M6x15`, `20` in `ISO 4762 M6x20`). A manufacturer's code that is "
            "not a length, such as the shank code `2` in `PEM CLS-M4-2`, is "
            "not reported here."
        ),
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("15"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    grip_range: Optional[GripRange] = Field(
        None,
        description=(
            "The grip range of the fastener, if stated: the material "
            "thickness it can be set in (e.g. 0.5 mm to 3 mm for a blind "
            "rivet nut `M8 0.5-3`)."
        ),
    )


class Fastener(FastenerSpecification, Feature):
    """
    Represents a fastener as a callout on the drawing specifies it (e.g.
    `3x PEM CLS-M4-2`, `4x DIN 929 M12`, `6x weld stud M6x15`).
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of pieces. Must be at least 1.",
        examples=[3],
    )
    note: Optional[str] = Field(
        None,
        description=(
            "Placement text the callout adds, as written (e.g. `pointing "
            "inward`), if any. It says on which side or in which direction the "
            "fastener is fitted, which matters to the manufacturing step."
        ),
        examples=["pointing inward"],
    )


class MaterialCombination(Reference):
    """
    List of Materials that need to be combined
    (Material_A and Material_B) is a material combination
    """

    material_combination: list[Material] = Field(
        ...,
        description="List of materials that need to be used together.",
    )


class BillOfMaterialRow(BaseModel):
    """
    Represents a single row in a bill of material (BOM) table.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    position: Optional[str] = Field(
        None,
        description="Position Number of the part on the assembly, defined using position bubbles.",
    )
    part_number: Optional[str] = Field(
        None,
        description="Part Number of the parts listed in the bill of material.",
    )
    designation: Optional[str] = Field(
        None,
        description="Designation/Title of the part listed in the bill of material.",
    )
    material_options: list[MaterialCombination] = Field(
        default_factory=list,
        description="List of possible MaterialCombinations",
    )
    quantity: Optional[Quantity] = Field(
        None, description="Physical quantity in the string format of Pint."
    )
    unit_weight: Optional[Quantity] = Field(
        None, description="Unit Weight of the parts listed in the bill of material."
    )
    fastener: Optional[FastenerSpecification] = Field(
        None,
        description=(
            "The fastener the row lists (e.g. a press-in nut `PEM CLS-M4-2`, "
            "a weld nut `DIN 929 M12` or a screw `ISO 4762 M6x20`), when its "
            "designation, part number or standard reads as one. None for "
            "every other row."
        ),
    )
    length: Optional[str] = Field(
        None,
        description=(
            "Text of the row's length column, as written on the drawing: "
            "typically the cut length of a profile, bar or tube. None when "
            "the table has no such column or the cell is empty."
        ),
        examples=["1250"],
    )
    dimensions: Optional[str] = Field(
        None,
        description=(
            "Text of the row's dimensions column, as written on the drawing. "
            "None when the table has no such column or the cell is empty."
        ),
        examples=["40x40x3"],
    )
    surface: Optional[str] = Field(
        None,
        description=(
            "Text of the row's surface column, as written on the drawing: "
            "the finish or surface treatment of the part. None when the "
            "table has no such column or the cell is empty."
        ),
        examples=["galvanized"],
    )
    raw_part: Optional[str] = Field(
        None,
        description=(
            "Text of the row's raw part column, as written on the drawing: "
            "the blank or semi-finished product the part is made from. None "
            "when the table has no such column or the cell is empty."
        ),
        examples=["Round bar 30"],
    )
    raw_dimensions: Optional[str] = Field(
        None,
        description=(
            "Text of the row's raw dimensions column, as written on the "
            "drawing: the size of the blank before machining. None when the "
            "table has no such column or the cell is empty."
        ),
        examples=["Ø30x125"],
    )
    sheet_number: Optional[str] = Field(
        None,
        description=(
            "Text of the row's sheet column, as written on the drawing: the "
            "sheet of the drawing set that shows the part. None when the "
            "table has no such column or the cell is empty."
        ),
        examples=["2"],
    )
    description: Optional[str] = Field(
        None,
        description=(
            "Text of the row's description column, as written on the "
            "drawing: a free-text description of the part, kept apart from "
            "its name in `designation`. None when the table has no such "
            "column or the cell is empty."
        ),
        examples=["Welded frame, deburred and primed"],
    )


class BillOfMaterial(Reference):
    """
    Represents a bill of material (BOM) table in a technical drawing.
    """

    rows: List[BillOfMaterialRow] = Field(
        ...,
        description="List of rows in the bill of material.",
    )


class RevisionTableRow(BaseModel):
    """
    Represents a single row in a revision table, documenting changes made
    to a drawing or technical document.
    """

    revision_serial: Optional[str] = Field(
        None,
        description=(
            "Serial number used to identify the revision, typically indicated by "
            "letters (e.g., 'A', 'B') or numbers (e.g., '01', '02')."
        ),
        examples=["A"],
    )

    description: str = Field(
        ...,
        description="Description of the change or revision made.",
        examples=["Added dimension to part edge."],
    )

    revision_date: Optional[date] = Field(
        None,
        description="The date when the revision was implemented.",
        examples=["2025-01-24"],
    )


class RevisionTable(Reference):
    """
    Represents a revision table in a technical drawing, documenting changes made
    """

    rows: list[RevisionTableRow] = Field(
        ...,
        description="List of rows in the revision table.",
    )


class Note(Feature):
    """
    Represents a note in a technical drawing.
    """

    note_type: NoteType = Field(
        ...,
        description=(
            "The type of the note, specifying whether it is a canvas note, sectional note, "
            "or a sectional feature."
        ),
    )


class Radius(Feature):
    """
    Represents a radius feature in an engineering or technical drawing.
    """

    quantity: int = Field(
        ...,
        ge=0,
        description="The quantity or value associated with the measurement, must be non-negative.",
    )
    curvature_type: Optional[CurvatureType] = Field(
        None,
        description="The type of curvature for the radius, such as concave or convex. This is only set if the label explicitly states it (e.g., 'R10 concave').",
    )
    size: Size = Field(
        ...,
        description="Details about the size, including type, nominal value, tolerance, and unit.",
    )
    depth: Optional[Depth] = Field(
        None,
        description=(
            "The depth of the radius, if stated: a radius milled into a face "
            "with its depth after the depth symbol (e.g. `1.2` in `R3 ↧1.2`)."
        ),
        examples=[
            Depth(
                size=Size(
                    size_type=SizeType.LINEAR,
                    value=Decimal("1.2"),
                    tolerance=None,
                    unit="millimeter",
                ),
                depth_type=DepthType.SIZE,
            )
        ],
    )


class Angle(Feature):
    """
    Represents an angle dimension in an engineering or technical drawing,
    such as the value on a dimension arc or an angle written on a leader
    (e.g., `4x 90°`, `30° ±0.5°`).
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of times the angle occurs (e.g., 4 for `4x 90°`). Must be at least 1.",
        examples=[4],
    )
    size: Size = Field(
        ...,
        description="The angle, in degrees, with its tolerance when the drawing states one.",
        examples=[
            Size(
                size_type=SizeType.ANGULAR,
                value=Decimal("90"),
                tolerance=None,
                unit="degree",
            )
        ],
    )


class Undercut(Feature):
    """
    Represents an undercut specified by a standard: a thread undercut (e.g.
    `DIN 76-B`) or a relief groove at a shoulder (e.g. `DIN 509-E0,8x0,3`).
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of undercuts or instances. Must be at least 1.",
        examples=[1],
    )
    undercut_type: UndercutType = Field(
        ...,
        description="Whether this is a thread undercut or a relief groove.",
        examples=[UndercutType.RELIEF_GROOVE],
    )
    standard: str = Field(
        ...,
        description="The standard the undercut is specified by, as written on the drawing.",
        examples=["DIN 509"],
    )
    form: Optional[str] = Field(
        None,
        description="The form defined by the standard (e.g. `B` for DIN 76, `E` for DIN 509), if stated.",
        examples=["E"],
    )
    radius: Optional[Size] = Field(
        None,
        description="The radius of the groove, if stated (e.g. `0.8` in `E0,8x0,3`).",
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("0.8"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    depth: Optional[Size] = Field(
        None,
        description="The depth of the groove, if stated (e.g. `0.3` in `E0,8x0,3`).",
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("0.3"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )


class KeySlot(Feature):
    """
    Represents a slot (keyway) for a parallel key, also called a feather key,
    specified by a standard (e.g. `DIN 6885 A 8x7x56`).
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of key slots or instances. Must be at least 1.",
        examples=[1],
    )
    standard: str = Field(
        ...,
        description="The standard the key is specified by, as written on the drawing.",
        examples=["DIN 6885"],
    )
    form: Optional[str] = Field(
        None,
        description="The form of the key defined by the standard (e.g. `A` for round ends), if stated.",
        examples=["A"],
    )
    key_width: Size = Field(
        ...,
        description="The width of the key, and so of the slot (e.g. `8` in `8x7x56`).",
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("8"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    key_height: Optional[Size] = Field(
        None,
        description="The height of the key (e.g. `7` in `8x7x56`), if stated.",
    )
    key_length: Optional[Size] = Field(
        None,
        description="The length of the key, and so of the slot (e.g. `56` in `8x7x56`), if stated.",
    )


class CenterHole(Feature):
    """
    Represents a center hole specified by a standard (e.g.
    `DIN 332-A 2,5x5,3`, `ISO 6411-A 2/4.25`, `DIN 332-D M16`).

    A drawing may also state only whether a center hole may remain, without
    naming a standard or a size (e.g. `Center hole permitted`). Such a center
    hole has no `standard` and carries its `requirement`.
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of center holes or instances. Must be at least 1.",
        examples=[2],
    )
    standard: Optional[str] = Field(
        None,
        description=(
            "The standard the center hole is specified by, as written on the "
            "drawing, or None when the drawing names none (e.g. "
            "`Center hole permitted`, which states only the requirement)."
        ),
        examples=["DIN 332"],
    )
    form: Optional[str] = Field(
        None,
        description=(
            "The form defined by the standard (e.g. `A`, `B`, `R`, or `D`, "
            "`DR`, `DS` for the threaded forms of DIN 332-2), if stated."
        ),
        examples=["A"],
    )
    pilot_diameter: Optional[Size] = Field(
        None,
        description=(
            "The diameter of the pilot hole (e.g. `2.5` in `A 2,5x5,3`), if "
            "stated. For the threaded forms of DIN 332-2 the pilot is the "
            "thread's core hole and is normally not written."
        ),
        examples=[
            Size(
                size_type=SizeType.DIAMETER,
                value=Decimal("2.5"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    outer_diameter: Optional[Size] = Field(
        None,
        description=(
            "The outer diameter of the countersink (e.g. `5.3` in `A 2,5x5,3`), "
            "if stated. For the threaded forms of DIN 332-2 this is the "
            "countersink's outer diameter d4. A drawing may state the "
            "countersink's two diameters d3 x d4 instead of the thread (e.g. "
            "`DIN 332-D 8,4x12,2`, the row for M8): `12.2` is d4, and d3 "
            "(`8.4`) is fixed by the thread in the standard's table, so it "
            "is carried by `thread` rather than by a field of its own."
        ),
    )
    requirement: Optional[CenterHoleRequirement] = Field(
        None,
        description="Whether the center hole must, may or must not remain on the finished part, if stated.",
    )
    thread: Optional[ThreadUnion] = Field(
        None,
        description=(
            "The thread in a threaded center hole (e.g. `M16` in "
            "`DIN 332-D M16`, DIN 332-2 forms D, DR and DS), or None for a "
            "center hole without a thread. A pitch that is not written is "
            "the standard coarse pitch."
        ),
    )


class Slot(Feature):
    """
    Represents an elongated hole with round ends (German "Langloch"), e.g.
    `3x Langloch Ø 10` or `2x Langloch 14x15`.

    This is a through or blind slot sized by its own width and length. It is
    distinct from a `KeySlot`, which is the keyway for a parallel key and is
    specified by a standard.
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of slots or instances. Must be at least 1.",
        examples=[3],
    )
    width: Size = Field(
        ...,
        description=(
            "The width of the slot, which is also the diameter of its round "
            "ends (e.g. `10` in `Slot Ø10`, `14` in `14x15`). When two sizes "
            "are written, the smaller. Reported as a linear size even when it "
            "is written with `Ø`; the label keeps the `Ø`."
        ),
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("10"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    length: Optional[Size] = Field(
        None,
        description=(
            "The overall length of the slot as written on the drawing (e.g. "
            "`15` in `14x15`), if stated. When two sizes are written, the "
            "larger."
        ),
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("15"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )


class RetainingRingGroove(Feature):
    """
    Represents a groove for a retaining ring (circlip), e.g.
    `DIN 471 30x1,5` on a shaft, `DIN 472 42x1,75` in a bore, or a ring
    named by its maker's designation such as `Seeger RB 042`.
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of retaining ring grooves or instances. Must be at least 1.",
        examples=[1],
    )
    standard: Optional[str] = Field(
        None,
        description="The standard the retaining ring is specified by, as written on the drawing, if one is named.",
        examples=["DIN 471"],
    )
    ring_side: Optional[RetainingRingSide] = Field(
        None,
        description="Whether the ring sits on a shaft or in a bore, if known.",
        examples=[RetainingRingSide.SHAFT],
    )
    nominal_diameter: Optional[Size] = Field(
        None,
        description=(
            "The diameter of the shaft or bore the ring is for (e.g. `30` in "
            "`DIN 471 30x1,5`), if stated."
        ),
        examples=[
            Size(
                size_type=SizeType.DIAMETER,
                value=Decimal("30"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    ring_thickness: Optional[Size] = Field(
        None,
        description="The thickness of the ring (e.g. `1.5` in `DIN 471 30x1,5`), if stated.",
        examples=[
            Size(
                size_type=SizeType.LINEAR,
                value=Decimal("1.5"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    designation: Optional[str] = Field(
        None,
        description=(
            "The manufacturer's designation of the ring as written on the "
            "drawing (e.g. `RB 042`), if one is used. It is reported as "
            "written and not decoded."
        ),
        examples=["RB 042"],
    )
    manufacturer: Optional[str] = Field(
        None,
        description="The manufacturer, if the drawing names one.",
        examples=["Seeger"],
    )


class Spline(Feature):
    """
    Represents a straight-sided spline specified by standard, e.g.
    `ISO 14 - 8 x 36 x 40`: 8 splines with a minor diameter of 36 and a
    major diameter of 40. A tolerance class may follow each diameter
    (`ISO 14 - 6 x 23 f7 x 26 a11`) and is reported as the diameter's fit.
    The width of a spline is fixed by the standard and is not reported.
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of splined features or instances. Must be at least 1.",
        examples=[1],
    )
    standard: str = Field(
        ...,
        description="The standard the spline is specified by, as written on the drawing.",
        examples=["ISO 14"],
    )
    spline_side: Optional[SplineSide] = Field(
        None,
        description=(
            "Whether the callout specifies the shaft or the hub, if known: from "
            "a word on the drawing, or from the tolerance classes (lower case "
            "for a shaft, capitals for a hub)."
        ),
        examples=[SplineSide.SHAFT],
    )
    number_of_splines: int = Field(
        ...,
        ge=1,
        description="The number of splines around the circumference (e.g. `8` in `8 x 36 x 40`).",
        examples=[8],
    )
    minor_diameter: Size = Field(
        ...,
        description=(
            "The minor diameter (e.g. `36` in `8 x 36 x 40`), with its "
            "tolerance class as the fit, if stated."
        ),
        examples=[
            Size(
                size_type=SizeType.DIAMETER,
                value=Decimal("36"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    major_diameter: Size = Field(
        ...,
        description=(
            "The major diameter (e.g. `40` in `8 x 36 x 40`), with its "
            "tolerance class as the fit, if stated."
        ),
        examples=[
            Size(
                size_type=SizeType.DIAMETER,
                value=Decimal("40"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )


class InvoluteSpline(Feature):
    """
    Represents an involute spline specified by standard, e.g.
    `DIN 5480 - W 40 x 2 x 30 x 18 x 8f`: a shaft (`W`) with a reference
    diameter of 40, module 2, a 30 degree pressure angle, 18 teeth and the
    tolerance class `8f` (quality 8, deviation f). A hub is written with `N`
    and its class in capitals (`9H`).
    """

    quantity: int = Field(
        ...,
        ge=1,
        description="The number of splined features or instances. Must be at least 1.",
        examples=[1],
    )
    standard: str = Field(
        ...,
        description="The standard the spline is specified by, as written on the drawing.",
        examples=["DIN 5480"],
    )
    spline_side: Optional[SplineSide] = Field(
        None,
        description=(
            "Whether the callout specifies the shaft or the hub, if known: from "
            "the letter (`W` for a shaft, `N` for a hub), a word on the drawing, "
            "or the tolerance class (lower case for a shaft, capitals for a hub)."
        ),
        examples=[SplineSide.SHAFT],
    )
    reference_diameter: Size = Field(
        ...,
        description="The reference diameter (e.g. `40` in `W 40 x 2 x 30 x 18`).",
        examples=[
            Size(
                size_type=SizeType.DIAMETER,
                value=Decimal("40"),
                tolerance=None,
                unit="millimeter",
            )
        ],
    )
    module: Decimal = Field(
        ...,
        gt=0,
        description="The module in millimeters (e.g. `2` in `W 40 x 2 x 30 x 18`).",
        examples=[Decimal("2")],
    )
    pressure_angle: Optional[Decimal] = Field(
        None,
        description="The pressure angle in degrees (e.g. `30`), if written.",
        examples=[Decimal("30")],
    )
    number_of_teeth: int = Field(
        ...,
        ge=1,
        description="The number of teeth (e.g. `18` in `W 40 x 2 x 30 x 18`).",
        examples=[18],
    )
    tolerance_class: Optional[str] = Field(
        None,
        description=(
            "The tolerance class as written: quality and deviation, e.g. `8f` "
            "for a shaft, `9H` for a hub, or `9H/8f` for a fit of the two."
        ),
        examples=["8f"],
    )


class UnitSystem(Reference):
    """
    Represents the unit system used in the technical drawing
    """

    unit_system_type: UnitSystemType


class PageAssessment(BaseModel):
    """What one page turned out to be, and whether it shows welding.

    Two answers from a single look at the page, kept in one object because
    they were made together and kept as separate fields because they are
    independent: a page nobody could categorise may still plainly carry weld
    callouts, so an unhelpful `page_type` says nothing about
    `has_welding_symbols`.
    """

    page_type: PageType = Field(
        PageType.MISCELLANEOUS,
        description=(
            "What kind of page this is. COMPONENT_DRAWING and "
            "ASSEMBLY_DRAWING are interpreted; the others are recognised so "
            "you learn early that the rest of your asks will come back empty. "
            "MISCELLANEOUS also covers a page we looked at and could not "
            "place."
        ),
    )
    has_welding_symbols: bool = Field(
        False,
        description=(
            "Whether the page carries welding callouts. Presence only, never "
            "which weld: the symbol's flag and its lettering are too small to "
            "read reliably at the resolution this is judged at, while the "
            "callout as a whole is not. Answered False when unsure, so a True "
            "is worth more than a False."
        ),
    )
    description: str = Field(
        "",
        description=(
            "One short sentence saying what this page shows, in plain "
            "language. Most useful when `page_type` is MISCELLANEOUS, which "
            "on its own tells you only that the page is not one of the "
            "categories: the sentence is what tells you whether you sent a "
            "cover sheet, a specification, a photograph or something we "
            "simply have no name for yet. Empty when no description was "
            "produced. Written from a downscaled image, so it describes what "
            "the page IS and never quotes a dimension or a tolerance off it."
        ),
        examples=[
            "A dimensioned drawing of a turned shaft with a keyway.",
            "A cover sheet listing the drawings in this package.",
            "A photograph of a printed drawing, taken at an angle.",
        ],
    )


class ProcessingTimeEstimate(BaseModel):
    """How long this document is likely to take to read.

    Deliberately a **range and not a single number**. Werk24's processing time
    has a long right tail — the median is around half a minute while the 99th
    percentile is over two — so a point estimate would be wrong in the only
    case where being wrong is expensive: the request you are still waiting on.
    Show `seconds_p50` to a user; size timeouts and progress bars against
    `seconds_p95`.

    The estimate is made from the document's **sheet size** at the moment the
    file is read, before any interpretation, so it is available almost
    immediately and does not depend on what the drawing turns out to contain.

    Deliberately not from page count, which is the obvious candidate and is
    wrong: measured over 4,639 requests, two-page documents come back faster
    than one-page ones (median 9.3 s against 18.7 s), almost certainly because
    a two-page PDF is usually a drawing plus a cover. Scaling by it would make
    the estimate worse.
    """

    seconds_p50: float = Field(
        ...,
        gt=0,
        description=(
            "Median expected processing time in seconds. Half of comparable "
            "documents finish faster than this."
        ),
        examples=[16.5, 34.9],
    )
    seconds_p95: float = Field(
        ...,
        gt=0,
        description=(
            "95th-percentile expected processing time in seconds. Size "
            "timeouts against this rather than against the median."
        ),
        examples=[48.0, 120.0],
    )

    @model_validator(mode="after")
    def _percentiles_are_ordered(self) -> "ProcessingTimeEstimate":
        """A 95th percentile below the median is not a distribution.

        Checked because this object exists to be acted on: a caller sizing a
        timeout against `seconds_p95` would silently get a shorter one than
        the median it is meant to bound, and nothing downstream would notice.

        Equality is allowed. A sheet size with few observations can genuinely
        report the same value at both percentiles, and rejecting that would
        turn a thin distribution into an error.
        """
        if self.seconds_p95 < self.seconds_p50:
            raise ValueError(
                f"seconds_p95 ({self.seconds_p95}) is below seconds_p50 "
                f"({self.seconds_p50}); percentiles must not decrease"
            )
        return self


class ProjectionMethod(Reference):
    """Projection Method according to ISO 128"""

    projection_method: ProjectionMethodType


class PrimaryProcessCutting(BaseModel):
    """
    Represents a cutting process in a technical drawing.
    """

    primary_process: Literal[PrimaryProcessType.CUTTING] = PrimaryProcessType.CUTTING
    requires_bending: Optional[bool] = Field(
        None,
        description="Whether the cutting process requires bending.",
    )


class PrimaryProcessTurning(BaseModel):
    primary_process: Literal[PrimaryProcessType.TURNING] = PrimaryProcessType.TURNING
    requires_secondary_milling: bool = Field(
        ...,
        description="Whether the turning process requires secondary milling.",
    )


class PrimaryProcessMilling(BaseModel):
    primary_process: Literal[PrimaryProcessType.MILLING] = PrimaryProcessType.MILLING
    axis_count: Optional[int] = Field(
        None,
        description="The number of axes used in the milling process.",
    )


PrimaryProcessUnion = Union[
    PrimaryProcessCutting, PrimaryProcessTurning, PrimaryProcessMilling
]


class Polygon(BaseModel):
    """
    Represents a polygon area in the drawing.
    """

    coordinate_space: CoordinateSpace = Field(
        ...,
        description="The coordinate space used to define the polygon, such as absolute or relative.",
    )
    coordinates: list[tuple[int, int]] = Field(
        ...,
        description="A list of x,y tuples representing the vertices of the polygon.",
    )


class VolumeEstimate(Quantity):
    """
    Represents a volume estimate for a part or feature.
    """

    volume_estimate_type: VolumeEstimateType = Field(
        ...,
        description="The type of volume estimate, such as gross or net volume.",
    )


class ReferencePosition(BaseModel):
    """
    Where a reference sits on the drawing, and where its text is.

    Every feature, note and title-block entry in a response carries a
    `reference_id`; this answer gives the position for each id. The
    coordinates are pixels of the sheet image (`AskSheetImages`), with the
    origin in the top-left corner and y growing downwards.

    `polygon` is where the feature is, and its shape depends on the feature:

    - a dimension, chamfer, thread or bore: two points, the two ends of the
      dimension line;
    - a radius: two points, the tip and the tail of its leader;
    - an angle: the band of its arc, or the box of a leader callout;
    - a GD&T frame: the outline of the frame;
    - a surface roughness: the outline of the symbol;
    - a title-block entry, a general tolerance, a material or a bill of
      material: the outline of the table cell;
    - a note or a callout: the outline of its text.

    `label_polygon` is the area of the text alone, the same four-corner
    rectangle for every kind of feature. To highlight or balloon what a
    person reads, use `label_polygon`; to draw where the feature itself
    lies, use `polygon`.
    """

    reference_id: int = Field(
        ...,
        description="Reference ID to identify the object.",
        examples=[12345],
    )
    polygon: Optional[Polygon] = Field(
        ...,
        description=(
            "Where the feature lies on the sheet image. Two points for a "
            "feature drawn as a line (a dimension: the two ends of its "
            "dimension line; a radius: the tip and the tail of its leader), "
            "an outline of three or more points otherwise (a GD&T frame, a "
            "roughness symbol, a table cell, a note, the band of an angle). "
            "No coordinates when the reference has no single place on the "
            "drawing, such as the projection method."
        ),
    )
    label_polygon: Optional[Polygon] = Field(
        None,
        description=(
            "The area of the text that belongs to the reference, such as the "
            "value of a dimension, as the four corners of the smallest "
            "rectangle around it. The rectangle turns with the text, so a "
            "rotated label is enclosed without any calculation on your side. "
            "The corners start at the top-left of the text and go clockwise "
            "on the page, so the first edge runs along the text. Drawings "
            "are written to be read from the bottom or from the right of the "
            "sheet, so a text whose rectangle is wider than it is tall reads "
            "left to right, and one that is taller than wide reads bottom to "
            "top. Sent for every reference with text of its own; where "
            "`polygon` already outlines the text (a GD&T frame, a table "
            "cell), it is that outline's rectangle. Same coordinate space as "
            "`polygon`. None when the reference has no text of its own, or "
            "when the server did not send it."
        ),
    )


class RedactionKeyword(BaseModel):
    """
    A class that represents a keyword to redact from the drawing.
    """

    keyword: str = Field(..., description="The keyword to redact from the drawing.")


class RedactionZone(BaseModel):
    """
    A class that represents a redacted area in the drawing.
    """

    redaction_zone_type: RedactionZoneType
    polygon: Polygon = Field(
        ...,
        description="A list of x,y tuples representing the vertices of the redacted area.",
    )


class RedactionArea(BaseModel):
    """
    An area the caller wants redacted on one page of a PDF.

    Coordinates are PDF points (1/72 inch) on the page as a viewer shows
    it, with the page's rotation applied, measured from its top-left
    corner. ``PageTransform`` turns a sheet-image pixel into this space.
    """

    page_index: int = Field(
        ...,
        ge=0,
        description="Index of the page in the submitted PDF, starting at 0.",
    )
    x0: float = Field(..., description="Left edge, in points.")
    y0: float = Field(..., description="Top edge, in points.")
    x1: float = Field(..., description="Right edge, in points.")
    y1: float = Field(..., description="Bottom edge, in points.")

    @model_validator(mode="after")
    def _has_area(self) -> "RedactionArea":
        if not (self.x1 > self.x0 and self.y1 > self.y0):
            raise ValueError("A redaction area needs x1 > x0 and y1 > y0.")
        return self


class PageTransform(BaseModel):
    """
    How a pixel of a sheet image maps onto the PDF page it was read from.

    ``matrix`` is ``(a, b, c, d, e, f)``: a pixel position ``(x, y)`` on the
    sheet image (edges, so the top-left corner of the image is ``(0, 0)``)
    lies at ``(a*x + c*y + e, b*x + d*y + f)`` on the page, in the
    coordinates ``RedactionArea`` uses.
    """

    page_index: int = Field(
        ...,
        ge=0,
        description="Index of the page in the submitted PDF, starting at 0.",
    )
    page_width: float = Field(
        ..., description="Width of the page as displayed, in points."
    )
    page_height: float = Field(
        ..., description="Height of the page as displayed, in points."
    )
    matrix: tuple[float, float, float, float, float, float] = Field(
        ...,
        description="Affine map (a, b, c, d, e, f) from sheet-image pixels to page points.",
    )


class BoundingDimensions(BaseModel):
    """
    Represents the bounding dimensions of a component.
    """

    enclosing_cuboid: Optional[GeometryCuboid] = Field(
        None,
        description="The enclosing cuboid of the component.",
    )
    enclosing_cylinder: Optional[GeometryCylinder] = Field(
        None,
        description="The enclosing cylinder of the component.",
    )
    annotations_complete: bool = Field(
        True,
        description=(
            "Whether the drawing dimensions the component's outermost "
            "geometry. False when features that extend the envelope carry no "
            "dimension of their own - tabs, winglets, lugs, standoffs, "
            "welded-on brackets - in which case the bounding dimensions are a "
            "lower bound on the true envelope rather than an exact figure. "
            "See `completeness_note` for the reason."
        ),
        examples=[True],
    )
    completeness_note: Optional[str] = Field(
        None,
        description=(
            "Plain-language explanation of why the bounding dimensions are "
            "only a lower bound. Set together with "
            "`annotations_complete=False`, and null otherwise."
        ),
        examples=[
            "The winglets on the side panels carry no dimensions, so the "
            "depth is a lower bound and the true envelope is slightly larger."
        ],
    )


class Certification(BaseModel):
    """
    Represents a certification or compliance mark on a part or drawing.
    """

    certification_type: CertificationType = Field(
        ...,
        description="The type of certification, such as CE, UL, or ISO.",
        examples=[CertificationType.EAR],
    )

    raw_ocr: Optional[str] = Field(
        None,
        description="Raw OCR text extracted from the drawing that contains the certification information.",
        examples=["Requires Certificate of Compliance"],
    )
