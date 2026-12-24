import rawCatalog from "@excel-data/ribbon_catalog.json";

export type CatalogLanguage = "both" | "vi" | "en";

/** Loại thẻ: thẻ chính luôn hiện, thẻ ngữ cảnh chỉ hiện khi chọn đối tượng, còn lại không nằm trên Ribbon. */
export type RibbonTabCategory = "main" | "contextual" | "special" | "context_menu" | "off_ribbon";

/** Một chức năng trên Ribbon; `children` là các chức năng con nằm trong menu/thư viện của nó. */
export interface RibbonNode {
  /** Khóa duy nhất theo đường đi (thẻ/nhóm/cha/mã) vì cùng một mã có thể nằm ở nhiều nơi. */
  key: string;
  id: string;
  /** Mã thẻ thật trong Excel (AutomationId), rỗng nếu lệnh không nằm trên thẻ nào. */
  tab: string;
  group: string;
  labelVi: string;
  labelEn: string;
  hasVi: boolean;
  /** Tên tiếng Anh lấy từ dữ liệu Excel; `false` nghĩa là tên tạm suy ra từ mã. */
  hasEn: boolean;
  kind: string;
  verified: boolean;
  children: RibbonNode[];
}

export interface RibbonGroup {
  id: string;
  labelVi: string;
  labelEn: string;
  nodes: RibbonNode[];
  total: number;
}

export interface RibbonTab {
  id: string;
  category: RibbonTabCategory;
  labelVi: string;
  labelEn: string;
  groups: RibbonGroup[];
  total: number;
}

/** Kết quả tìm kiếm: chức năng cùng đường đi Thẻ › Nhóm › Chức năng cha. */
export interface RibbonSearchHit {
  node: RibbonNode;
  tab: RibbonTab;
  group: RibbonGroup;
  ancestors: RibbonNode[];
}

interface RawControl {
  id: string;
  kind?: string;
  tab?: string;
  group?: string;
  parent?: string;
  outer_parent?: string;
  name_en?: string;
  uia_names?: string[];
}

interface RawCatalogShape {
  names_vi?: Record<string, string>;
  verified?: { controls?: { id: string; tab?: string }[] }[];
  controls?: RawControl[];
}

type Label = [vi: string, en: string];
const FILE_TAB = "FileBackstage";
const CONTEXT_MENU_TAB = "ContextMenus";
const OFF_RIBBON_TAB = "OffRibbon";
const OTHER_GROUP = "OtherCommands";

/** Thẻ hiển thị, theo đúng thứ tự trên Excel. Mỗi phần tử: [mã, loại, nhãn VI, nhãn EN]. */
const TABS: [string, RibbonTabCategory, string, string][] = [
  [FILE_TAB, "main", "Tệp", "File"],
  ["TabHome", "main", "Trang đầu", "Home"],
  ["TabInsert", "main", "Chèn", "Insert"],
  ["TabDrawInk", "main", "Vẽ", "Draw"],
  ["TabPageLayoutExcel", "main", "Bố trí trang", "Page Layout"],
  ["TabFormulas", "main", "Công thức", "Formulas"],
  ["TabData", "main", "Dữ liệu", "Data"],
  ["TabReview", "main", "Xem lại", "Review"],
  ["TabView", "main", "Xem", "View"],
  ["TabAutomate", "main", "Tự động hóa", "Automate"],
  ["TabDeveloper", "main", "Nhà phát triển", "Developer"],
  ["TabAddIns", "main", "Phần bổ trợ", "Add-ins"],
  ["HelpTab", "main", "Trợ giúp", "Help"],
  ["TabTableToolsDesignExcel", "contextual", "Bảng › Thiết kế bảng", "Table › Table Design"],
  [
    "TabPivotTableToolsOptions",
    "contextual",
    "PivotTable › Phân tích PivotTable",
    "PivotTable › PivotTable Analyze",
  ],
  ["TabPivotTableToolsDesign", "contextual", "PivotTable › Thiết kế", "PivotTable › Design"],
  [
    "TabPivotTableToolsDesignDeprecated",
    "contextual",
    "PivotTable › Tính toán (bản cũ)",
    "PivotTable › Calculations (legacy)",
  ],
  ["TabChartToolsDesignNew", "contextual", "Biểu đồ › Thiết kế biểu đồ", "Chart › Chart Design"],
  ["TabChartToolsFormatNew", "contextual", "Biểu đồ › Định dạng", "Chart › Format"],
  ["TabChartToolsDesign", "contextual", "Biểu đồ › Thiết kế (bản cũ)", "Chart › Design (legacy)"],
  ["TabChartToolsLayout", "contextual", "Biểu đồ › Bố trí (bản cũ)", "Chart › Layout (legacy)"],
  ["TabChartToolsFormat", "contextual", "Biểu đồ › Định dạng (bản cũ)", "Chart › Format (legacy)"],
  [
    "TabPivotChartToolsAnalyze",
    "contextual",
    "PivotChart › Phân tích PivotChart",
    "PivotChart › PivotChart Analyze",
  ],
  ["TabChartToolsDesignPivotChart", "contextual", "PivotChart › Thiết kế", "PivotChart › Design"],
  ["TabChartToolsFormatPivotChart", "contextual", "PivotChart › Định dạng", "PivotChart › Format"],
  [
    "TabPivotChartToolsDesign",
    "contextual",
    "PivotChart › Thiết kế (bản cũ)",
    "PivotChart › Design (legacy)",
  ],
  ["TabPivotChartToolsLayout", "contextual", "PivotChart › Bố trí (bản cũ)", "PivotChart › Layout (legacy)"],
  [
    "TabPivotChartToolsFormat",
    "contextual",
    "PivotChart › Định dạng (bản cũ)",
    "PivotChart › Format (legacy)",
  ],
  ["TabSparklineDesign", "contextual", "Biểu đồ mini (Sparkline)", "Sparkline"],
  ["TabSlicerDesign", "contextual", "Slicer", "Slicer"],
  ["TabTimeSlicerDesign", "contextual", "Dòng thời gian", "Timeline"],
  ["TabDrawingToolsFormat", "contextual", "Hình › Định dạng hình", "Shape › Shape Format"],
  ["TabPictureToolsFormat", "contextual", "Ảnh › Định dạng ảnh", "Picture › Picture Format"],
  ["TabGraphicsToolsFormat", "contextual", "Đồ họa › Định dạng đồ họa", "Graphics › Graphics Format"],
  ["TabSmartArtToolsDesign", "contextual", "SmartArt › Thiết kế SmartArt", "SmartArt › SmartArt Design"],
  ["TabSmartArtToolsFormat", "contextual", "SmartArt › Định dạng", "SmartArt › Format"],
  ["Tab3DModelToolsFormat", "contextual", "Mô hình 3D", "3D Model"],
  ["TabEquationToolsDesign", "contextual", "Phương trình", "Equation"],
  ["TabHeaderAndFooterToolsDesign", "contextual", "Đầu trang & Chân trang", "Header & Footer"],
  ["TabInkToolsPens", "contextual", "Bút mực", "Pens"],
  ["TabPowerQueryQueryEdit", "contextual", "Truy vấn", "Query"],
  ["TabBIVisualTools", "contextual", "Hình ảnh Power BI", "Power BI Visual"],
  ["TabAccessibleAuthoring", "contextual", "Trợ năng", "Accessibility"],
  ["TabPrintPreview", "special", "Xem trước khi in", "Print Preview"],
  ["TabBackgroundRemoval", "special", "Loại bỏ nền", "Background Removal"],
  [CONTEXT_MENU_TAB, "context_menu", "Menu chuột phải", "Right-click menus"],
  [OFF_RIBBON_TAB, "off_ribbon", "Lệnh không nằm trên Ribbon", "Commands not in the Ribbon"],
];

/** Các trang Backstage (bấm Tệp) gộp thành thẻ "Tệp", mỗi trang là một nhóm. */
const FILE_PAGES: Record<string, Label> = {
  TabOfficeStart: ["Trang chủ", "Home"],
  PlaceTabHome: ["Trang chủ", "Home"],
  TabRecent: ["Mở", "Open"],
  TabInfo: ["Thông tin", "Info"],
  TabSave: ["Lưu thành", "Save As"],
  TabPrint: ["In", "Print"],
  TabShare: ["Chia sẻ", "Share"],
  TabPublish: ["Xuất", "Export"],
  Publish2Tab: ["Phát hành", "Publish"],
  TabHelp: ["Tài khoản", "Account"],
  TabOfficeFeedback: ["Phản hồi", "Feedback"],
};

/** Biến thể của cùng một nhóm theo bản dựng/giấy phép: gộp lại để không trùng lặp. */
const GROUP_ALIASES: Record<string, string> = {
  GroupPythonChunkCommercialPreview: "GroupPythonChunk",
  GroupPythonChunkConsumerPreview: "GroupPythonChunk",
  GroupPythonChunkLFT: "GroupPythonChunk",
  GroupPowerQueryGetTransformDataSubscription19: "GroupPowerQueryGetTransformData",
  GroupPowerQueryData: "GroupPowerQueryGetTransformData",
  GroupPowerQueryDataSubscription: "GroupPowerQueryGetTransformData",
  GroupDataQueriesAndConnectionsWorkbookLinks: "GroupDataQueriesAndConnections",
  GroupAIAssistance: "GroupIdeas",
  GroupThreadedComments: "GroupComments",
  GroupArrangeWith3DEditor: "GroupArrange",
  GroupChartShapeStyles: "GroupShapeStyles",
  GroupPensOneNote: "GroupPens2",
};

/** Nhãn nhóm. Thứ tự khai báo là thứ tự hiển thị trong thẻ (theo Ribbon Excel). */
const GROUP_LABELS: Record<string, Label> = {
  // Trang đầu
  GroupClipboard: ["Bảng tạm", "Clipboard"],
  GroupFont: ["Phông chữ", "Font"],
  GroupAlignmentExcel: ["Căn chỉnh", "Alignment"],
  GroupNumber: ["Số", "Number"],
  GroupStyles: ["Kiểu", "Styles"],
  GroupCells: ["Ô", "Cells"],
  GroupEditingExcel: ["Chỉnh sửa", "Editing"],
  GroupClassifyLabelProtect: ["Độ nhạy cảm", "Sensitivity"],
  GroupOfficeExtensionsAddinFlyout: ["Phần bổ trợ", "Add-ins"],
  GroupIdeas: ["Phân tích", "Analysis"],
  GroupHomePowerOptions: ["Tùy chọn nguồn", "Power Options"],
  GroupActivation: ["Kích hoạt", "Activation"],
  // Chèn
  GroupInsertTablesExcel: ["Bảng", "Tables"],
  GroupInsertIllustrations: ["Minh họa", "Illustrations"],
  GroupCellControls: ["Điều khiển ô", "Cell Controls"],
  GroupOfficeExtension: ["Phần bổ trợ", "Add-ins"],
  GroupInsertChartsExcel: ["Biểu đồ", "Charts"],
  GroupPowerMap: ["Chuyến tham quan", "Tours"],
  GroupSparklinesInsert: ["Biểu đồ mini", "Sparklines"],
  GroupSlicerInsert: ["Bộ lọc", "Filters"],
  GroupInsertLinks: ["Liên kết", "Links"],
  GroupInsertComments: ["Bình luận", "Comments"],
  GroupInsertText: ["Văn bản", "Text"],
  GroupInsertSymbols: ["Ký hiệu", "Symbols"],
  // Vẽ
  GroupDrawingTools: ["Công cụ vẽ", "Drawing Tools"],
  GroupPens2: ["Bút", "Pens"],
  GroupWrite: ["Viết", "Write"],
  GroupInputMode: ["Chế độ nhập", "Input Mode"],
  GroupDrawWithTouch: ["Vẽ bằng cảm ứng", "Draw with Touch"],
  GroupInkConvertOneNote: ["Chuyển đổi", "Convert"],
  InkReplay: ["Phát lại", "Replay"],
  GroupPenAndInkHelp: ["Trợ giúp", "Help"],
  GroupInkClose: ["Đóng", "Close"],
  // Bố trí trang
  GroupThemesExcel: ["Chủ đề", "Themes"],
  GroupPageSetup: ["Thiết lập trang", "Page Setup"],
  GroupPageLayoutScaleToFit: ["Co giãn vừa khít", "Scale to Fit"],
  GroupPageLayoutSheetOptions: ["Tùy chọn trang tính", "Sheet Options"],
  GroupArrange: ["Sắp xếp", "Arrange"],
  // Công thức
  GroupFunctionLibrary: ["Thư viện hàm", "Function Library"],
  GroupNamedCells: ["Tên đã xác định", "Defined Names"],
  GroupFormulaAuditing: ["Kiểm tra công thức", "Formula Auditing"],
  GroupCalculation: ["Tính toán", "Calculation"],
  GroupPythonChunk: ["Python", "Python"],
  // Dữ liệu
  GroupPowerQueryGetTransformData: ["Lấy và chuyển đổi dữ liệu", "Get & Transform Data"],
  GroupGetExternalData: ["Lấy dữ liệu ngoài (bản cũ)", "Get External Data (legacy)"],
  GroupDataQueriesAndConnections: ["Truy vấn và kết nối", "Queries & Connections"],
  GroupConnections: ["Kết nối (bản cũ)", "Connections (legacy)"],
  GroupLinkedEntityConvert: ["Kiểu dữ liệu", "Data Types"],
  GroupSortFilter: ["Sắp xếp và lọc", "Sort & Filter"],
  GroupDataTools: ["Công cụ dữ liệu", "Data Tools"],
  GroupForecast: ["Dự báo", "Forecast"],
  GroupOutline: ["Dàn bài", "Outline"],
  // Xem lại
  GroupProofing: ["Kiểm lỗi", "Proofing"],
  GroupPerformance: ["Hiệu suất", "Performance"],
  GroupAccessibility: ["Trợ năng", "Accessibility"],
  GroupInsights: ["Thông tin chi tiết", "Insights"],
  GroupLanguage: ["Ngôn ngữ", "Language"],
  GroupChangesExcel: ["Thay đổi (bản cũ)", "Changes (legacy)"],
  GroupComments: ["Bình luận", "Comments"],
  GroupCommentsLegacy: ["Ghi chú", "Notes"],
  GroupProtectExcel: ["Bảo vệ", "Protect"],
  GroupInk: ["Viết tay", "Ink"],
  GroupLineage: ["Dòng dõi dữ liệu", "Lineage"],
  GroupDebug: ["Gỡ lỗi", "Debug"],
  // Xem
  GroupNamedSheetView: ["Dạng xem trang tính", "Sheet View"],
  GroupWorkbookViews: ["Dạng xem sổ làm việc", "Workbook Views"],
  GroupViewShowHide: ["Hiện", "Show"],
  GroupZoom: ["Thu phóng", "Zoom"],
  GroupWindow: ["Cửa sổ", "Window"],
  GroupMacros: ["Macro", "Macros"],
  GroupNightMode: ["Chế độ tối", "Dark Mode"],
  GroupViewDebug: ["Gỡ lỗi", "Debug"],
  // Tự động hóa
  GroupOfficeScripts: ["Office Scripts", "Office Scripts"],
  GroupScriptingTools: ["Công cụ tạo script", "Scripting Tools"],
  GroupPowerAutomate: ["Power Automate", "Power Automate"],
  // Nhà phát triển
  GroupCode: ["Mã", "Code"],
  GroupAddins: ["Phần bổ trợ", "Add-ins"],
  GroupControls: ["Điều khiển", "Controls"],
  GroupXml: ["XML", "XML"],
  // Trợ giúp
  GroupHelpAndSupport: ["Trợ giúp và hỗ trợ", "Help & Support"],
  GroupExcelCommunity: ["Cộng đồng", "Community"],
  // Thẻ ngữ cảnh
  GroupTableProperties: ["Thuộc tính", "Properties"],
  GroupTableTools: ["Công cụ", "Tools"],
  GroupTableExternalData: ["Dữ liệu bảng ngoài", "External Table Data"],
  GroupTableStyleOptions: ["Tùy chọn kiểu bảng", "Table Style Options"],
  GroupTableStylesExcel: ["Kiểu bảng", "Table Styles"],
  GroupPivotTableOptions: ["PivotTable", "PivotTable"],
  GroupPivotTableActiveField: ["Trường hiện hoạt", "Active Field"],
  GroupPivotTableGroup: ["Nhóm", "Group"],
  GroupPivotTableSort: ["Lọc", "Filter"],
  GroupPivotTableData: ["Dữ liệu", "Data"],
  GroupPivotActions: ["Hành động", "Actions"],
  GroupPivotTableCalculations: ["Tính toán", "Calculations"],
  GroupPivotTableTools: ["Công cụ", "Tools"],
  GroupPivotTableShowHide: ["Hiện", "Show"],
  GroupPivotTableLayout: ["Bố trí", "Layout"],
  GroupPivotTableStyleOptions: ["Tùy chọn kiểu PivotTable", "PivotTable Style Options"],
  GroupPivotTableStyles: ["Kiểu PivotTable", "PivotTable Styles"],
  GroupPivotTableCalculationsDeprecated: ["Tính toán (bản cũ)", "Calculations (legacy)"],
  GroupChartLayouts: ["Bố trí biểu đồ", "Chart Layouts"],
  GroupChartStyles: ["Kiểu biểu đồ", "Chart Styles"],
  GroupChartData: ["Dữ liệu", "Data"],
  GroupChartType: ["Loại", "Type"],
  GroupChartLocation: ["Vị trí", "Location"],
  GroupChartCurrentSelection: ["Vùng chọn hiện tại", "Current Selection"],
  GroupShapesChart: ["Chèn hình", "Insert Shapes"],
  GroupShapes: ["Chèn hình", "Insert Shapes"],
  GroupShapeStyles: ["Kiểu hình", "Shape Styles"],
  GroupWordArtStyles: ["Kiểu WordArt", "WordArt Styles"],
  GroupAltText: ["Trợ năng", "Accessibility"],
  GroupSize: ["Kích cỡ", "Size"],
  GroupChartLabels: ["Nhãn", "Labels"],
  GroupChartAxes: ["Trục", "Axes"],
  GroupChartBackground: ["Nền", "Background"],
  GroupChartAnalysis: ["Phân tích", "Analysis"],
  GroupChartProperties: ["Thuộc tính", "Properties"],
  GroupChartShapes: ["Chèn", "Insert"],
  GroupPivotChartActiveField: ["Trường hiện hoạt", "Active Field"],
  GroupPivotChartFilter: ["Lọc", "Filter"],
  GroupPivotChartData: ["Dữ liệu", "Data"],
  GroupPivotChartActions: ["Hành động", "Actions"],
  GroupPivotChartCalculations: ["Tính toán", "Calculations"],
  GroupPivotChartShowOrHide: ["Hiện/Ẩn", "Show/Hide"],
  GroupPivotChartOptions: ["PivotChart", "PivotChart"],
  GroupSparklineDataEdit: ["Biểu đồ mini", "Sparkline"],
  GroupSparklineType: ["Loại", "Type"],
  GroupSparklineDetailsShow: ["Hiện", "Show"],
  GroupSparklineStyle: ["Kiểu", "Style"],
  GroupSparklineGroup: ["Nhóm", "Group"],
  GroupSlicerOptions: ["Slicer", "Slicer"],
  GroupSlicerStyles: ["Kiểu Slicer", "Slicer Styles"],
  GroupSlicerRowColumnSize: ["Nút", "Buttons"],
  GroupTimeSlicerOptions: ["Dòng thời gian", "Timeline"],
  GroupTimelineStyles: ["Kiểu dòng thời gian", "Timeline Styles"],
  GroupTimeSlicerShowOptions: ["Hiện", "Show"],
  GroupPictureTools: ["Điều chỉnh", "Adjust"],
  GroupPictureStyles: ["Kiểu ảnh", "Picture Styles"],
  GroupImagePlay: ["Phát", "Play"],
  GroupPictureSize: ["Kích cỡ", "Size"],
  GroupGraphicsStyles: ["Kiểu đồ họa", "Graphics Styles"],
  GroupIcons: ["Thay đổi", "Change"],
  GroupGraphicsSize: ["Kích cỡ", "Size"],
  GroupSmartArtCreateGraphic: ["Tạo đồ họa", "Create Graphic"],
  GroupSmartArtLayouts: ["Bố trí", "Layouts"],
  GroupSmartArtQuickStyles: ["Kiểu SmartArt", "SmartArt Styles"],
  GroupSmartArtReset: ["Đặt lại", "Reset"],
  GroupSmartArtShapes: ["Hình", "Shapes"],
  GroupSmartArtSize: ["Kích cỡ", "Size"],
  GroupAdjust3DModel: ["Điều chỉnh", "Adjust"],
  Group3DModelStyles: ["Dạng xem mô hình 3D", "3D Model Views"],
  Group3DModelSize: ["Kích cỡ", "Size"],
  GroupEquationTools: ["Công cụ", "Tools"],
  GroupEquationSymbols: ["Ký hiệu", "Symbols"],
  GroupEquationStructures: ["Cấu trúc", "Structures"],
  GroupHeaderFooter: ["Đầu trang & Chân trang", "Header & Footer"],
  GroupHeaderFooterElements: ["Thành phần", "Elements"],
  GroupHeaderFooterNavigation: ["Dẫn hướng", "Navigation"],
  GroupHeaderFooterOptions: ["Tùy chọn", "Options"],
  GroupPensWrite: ["Viết", "Write"],
  GroupPens: ["Bút", "Pens"],
  GroupInkPens: ["Bút", "Pens"],
  GroupInkSelect: ["Chọn", "Select"],
  GroupInkFormat: ["Định dạng", "Format"],
  GroupPowerQueryQueryEdit: ["Chỉnh sửa", "Edit"],
  GroupPowerQueryQueryLoad: ["Tải", "Load"],
  GroupPowerQueryQueryData: ["Dữ liệu", "Data"],
  GroupPowerQueryQueryManage: ["Quản lý", "Manage"],
  GroupPowerQueryQueryCombine: ["Kết hợp", "Combine"],
  GroupPowerQueryQueryExport: ["Xuất", "Export"],
  GroupPrintPreviewPrint: ["In", "Print"],
  GroupPrintPreviewZoom: ["Thu phóng", "Zoom"],
  GroupPrintPreviewPreview: ["Xem trước", "Preview"],
  GroupBackgroundRemovalMode: ["Tinh chỉnh", "Refine"],
  GroupBackgroundRemovalClose: ["Đóng", "Close"],
  GroupBIVisualTools: ["Hình ảnh Power BI", "Power BI Visual"],
  GroupAccessibleAuthoringReview: ["Xem lại", "Review"],
  GroupAccessibleAuthoringStyle: ["Kiểu", "Styles"],
  GroupAccessibleAuthoringNames: ["Tên", "Names"],
  GroupAccessibleAuthoringColor: ["Màu", "Color"],
  GroupAccessibleAuthoringFormat: ["Định dạng", "Format"],
  GroupAccessibleAuthoringResources: ["Tài nguyên", "Resources"],
  // Lệnh ngoài Ribbon
  FileCommands: ["Lệnh tệp", "File commands"],
  ExcelOptions: ["Tùy chọn Excel", "Excel Options"],
  QuickAccess: ["Thanh truy cập nhanh & Ribbon", "Quick Access Toolbar & Ribbon"],
  FormulaBarArea: ["Thanh công thức & Hộp tên", "Formula Bar & Name Box"],
  PasteOptions: ["Tùy chọn dán", "Paste options"],
  BorderCommands: ["Đường viền", "Borders"],
  FormatCommands: ["Định dạng ô", "Cell formatting"],
  WindowView: ["Cửa sổ & dạng xem", "Window & View"],
  FormControls: ["Điều khiển biểu mẫu & ActiveX", "Form & ActiveX controls"],
  ShapeObjects: ["Hình & đối tượng", "Shapes & objects"],
  PictureCommands: ["Ảnh", "Picture"],
  MathSigns: ["Ký hiệu toán", "Math signs"],
  SpeakCells: ["Đọc ô", "Speak cells"],
  ShareReview: ["Chia sẻ & xem lại", "Share & Review"],
  DataCommands: ["Dữ liệu (bản cũ)", "Data (legacy)"],
  WebCommands: ["Web", "Web"],
  [OTHER_GROUP]: ["Lệnh khác", "Other commands"],
};

/** Nhãn menu chuột phải (phần sau tiền tố ContextMenu). */
const CONTEXT_MENU_LABELS: Record<string, Label> = {
  Cell: ["Ô", "Cell"],
  CellLayout: ["Ô (bố trí trang)", "Cell (Page Layout)"],
  Row: ["Dòng", "Row"],
  Column: ["Cột", "Column"],
  WorkbookPly: ["Thẻ trang tính", "Sheet tab"],
  ListRange: ["Ô trong bảng", "Table cell"],
  PivotTable: ["PivotTable", "PivotTable"],
  ChartArea: ["Vùng biểu đồ", "Chart Area"],
  ChartPlotArea: ["Vùng vẽ", "Plot Area"],
  ChartAxis: ["Trục", "Axis"],
  ChartTitle: ["Tiêu đề biểu đồ", "Chart Title"],
  ChartLegend: ["Chú giải", "Legend"],
  ChartDataSeries: ["Chuỗi dữ liệu", "Data Series"],
  ChartDataPoint: ["Điểm dữ liệu", "Data Point"],
  ChartDataLabel: ["Nhãn dữ liệu", "Data Label"],
  ChartGridlines: ["Đường lưới", "Gridlines"],
  Shape: ["Hình", "Shape"],
  Picture: ["Ảnh", "Picture"],
  TextEdit: ["Sửa văn bản", "Text edit"],
  Slicer: ["Slicer", "Slicer"],
  TimeSlicer: ["Dòng thời gian", "Timeline"],
  FormulaBar: ["Thanh công thức", "Formula Bar"],
  FormulaDropdown: ["Gợi ý công thức", "Formula AutoComplete"],
  AutoFill: ["Tự điền", "AutoFill"],
  "3DModel": ["Mô hình 3D", "3D Model"],
  Graphic: ["Đồ họa (biểu tượng)", "Graphic"],
  GraphicsCompatibility: ["Đồ họa (tương thích)", "Graphics (compatibility)"],
  Ink: ["Nét mực", "Ink"],
  ObjectsGroup: ["Nhóm đối tượng", "Grouped objects"],
  ObjectEditPoint: ["Điểm chỉnh sửa hình", "Edit Point"],
  ObjectEditSegment: ["Đoạn chỉnh sửa hình", "Edit Segment"],
  OfficeWebExtension: ["Phần bổ trợ web", "Web add-in"],
  ShapeConnector: ["Đường nối", "Connector"],
  ShapeFreeform: ["Hình tự do", "Freeform"],
  SmartArtBackground: ["Nền SmartArt", "SmartArt background"],
  SmartArtContentPane: ["Ngăn văn bản SmartArt", "SmartArt text pane"],
  SmartArtEditSmartArt: ["SmartArt", "SmartArt"],
  SmartArtEditText: ["Văn bản SmartArt", "SmartArt text"],
  SmartArtEdit1DShape: ["Đường trong SmartArt", "SmartArt line"],
  SmartArtEdit1DShapeText: ["Văn bản đường SmartArt", "SmartArt line text"],
  ChartAxisLabel: ["Nhãn trục", "Axis Label"],
  ChartAxisTitle: ["Tiêu đề trục", "Axis Title"],
  ChartBackWall: ["Tường sau", "Back Wall"],
  ChartSideWall: ["Tường bên", "Side Wall"],
  ChartWalls: ["Tường", "Walls"],
  ChartFloor: ["Sàn", "Floor"],
  ChartDataLabels: ["Các nhãn dữ liệu", "Data Labels"],
  ChartDataTable: ["Bảng dữ liệu", "Data Table"],
  ChartDisplayUnit: ["Đơn vị hiển thị", "Display Unit"],
  ChartDownBars: ["Thanh giảm", "Down Bars"],
  ChartUpBars: ["Thanh tăng", "Up Bars"],
  ChartDropLines: ["Đường thả", "Drop Lines"],
  ChartErrorBars: ["Thanh sai số", "Error Bars"],
  ChartHighLowLine: ["Đường cao-thấp", "High-Low Lines"],
  ChartLeaderLines: ["Đường dẫn", "Leader Lines"],
  ChartLegendEntry: ["Mục chú giải", "Legend Entry"],
  ChartParetoLine: ["Đường Pareto", "Pareto Line"],
  ChartSeriesLine: ["Đường chuỗi", "Series Lines"],
  ChartTrendline: ["Đường xu hướng", "Trendline"],
  ChartTrendlineLabel: ["Nhãn đường xu hướng", "Trendline Label"],
};

/** Lệnh "Commands Not in the Ribbon": xếp nhóm theo tiền tố mã. */
const OFF_RIBBON_RULES: [RegExp, string][] = [
  [
    /^(OpenOptions|ApplicationOptionsDialog|PrivacyOptionsDialog|WebOptionsDialog|RibbonCustomization)/,
    "ExcelOptions",
  ],
  [
    /^(Undo|Redo|Repeat|AutoSaveSwitch|QuickAccessToolbar|HideRibbon|MinimizeRibbon|FindTellMe)/,
    "QuickAccess",
  ],
  [/^(NameBox|FormulaBar)$/, "FormulaBarArea"],
  [/^(Paste|CopyAsPicture)/, "PasteOptions"],
  [/^Border/, "BorderCommands"],
  [
    /^(Align|Paragraph|Vertically|Strikethrough|Subscript|Superscript|FontColor|LightShading|DarkShading|Style|AutoFormat|CombineCharacters|SplitCells)/,
    "FormatCommands",
  ],
  [/^(Window|Freeze|ViewFullScreen|ViewMessageBar|CustomViews|Mdi|LeaveReader)/, "WindowView"],
  [/^(FormControl|ActiveX|MoreControls|TabOrder|PropertySheet|CodeEdit)/, "FormControls"],
  [/^(Shape|Object|Shadow|DrawingCanvas|Camera|ClipArt|Ink)/, "ShapeObjects"],
  [
    /^(Picture|Brightness|Contrast|AlternativeText|AltText|MarkAsDecorative|GenerateAutoAltText)/,
    "PictureCommands",
  ],
  [/(Sign|^Parenthesis(Left|Right))$/, "MathSigns"],
  [/^Speak/, "SpeakCells"],
  [/^(Review|Share|Collaborate|SendCopy|Outlook|CompareAndMerge|ExchangeFolder)/, "ShareReview"],
  [
    /^(DatabaseQuery|EditQuery|QueryParameters|GetExternal|Import|NewWebQuery|ListSynchronize|DataForm|SortDialogClassic|AutoFilterClassic|PivotTableReport|ScenarioGallery|Calculate)/,
    "DataCommands",
  ],
  [/^Web/, "WebCommands"],
];

/** Nút cấp cao nhất chỉ có trong bản khảo sát (không ghi nhóm): chỉ rõ nhóm chứa nó trên Ribbon. */
const ORPHAN_GROUP: Record<string, string> = {
  "TabHome/InternationalCurrency": "GroupNumber",
  "TabInsert/SlicerCreate": "GroupSlicerInsert",
  "TabData/DataModelMenu": "GroupDataTools",
  "TabData/AnalyzeData": "GroupIdeas",
  "TabView/ViewSheetGridlines": "GroupViewShowHide",
  "TabView/ViewSheetHeadings": "GroupViewShowHide",
  "TabView/MacroPlay": "GroupMacros",
  "TabFormulas/InsertPythonPreview": "GroupPythonChunk",
  "TabFormulas/InitPyEditorPreview": "GroupPythonChunk",
  "TabFormulas/PythonEditorPreview": "GroupPythonChunk",
  "TabFormulas/PythonClearGlobalsPreview": "GroupPythonChunk",
  "TabFormulas/PythonResetMenuPreview_Dropdown": "GroupPythonChunk",
  "TabView/MenuFocusCell_Dropdown": "GroupViewShowHide",
};

/** Nút có tên chuẩn chỉ bằng tiếng Anh: tên tiếng Việt để hiện trong trình soạn. */
const FALLBACK_VI_NAMES: Record<string, string> = {
  InsertCellstMenu: "Chèn (dòng, cột, ô)",
  TableDeleteRowsAndColumnsMenu: "Xóa (dòng, cột, ô)",
  CellsInsertSmart: "Chèn ô",
  CellsInsertDialog: "Chèn ô…",
  CellsDelete: "Xóa ô",
  CellsDeleteSmart: "Xóa ô…",
  SheetInsert: "Chèn trang tính",
  SheetDelete: "Xóa trang tính",
};

const SKIPPED_KINDS = new Set(["tab", "group", "dialog"]);
const MAX_DEPTH = 8;

const FALLBACK_EN_NAMES: Record<string, string> = {
  BordersAll: "All Borders",
  BordersGallery: "Borders",
  FilePrint: "Print",
  FileSaveAs: "Save As",
  FindDialogExcel: "Find",
  InsertCellstMenu: "Insert",
  MergeCenterMenu: "Merge Menu",
  PasteSpecialDialog: "Paste Special...",
  ReplaceDialog: "Replace",
  SortCustomExcel: "Custom Sort...",
  TableDeleteRowsAndColumnsMenu: "Delete",
};

function normalizeSearch(value: string): string {
  return value
    .normalize("NFD")
    .replaceAll(/[̀-ͯ]/g, "")
    .replaceAll("đ", "d")
    .replaceAll("Đ", "D")
    .toLowerCase()
    .trim();
}

/** Tên tạm cho nút chưa có tên chuẩn: tách mã idMso theo chữ hoa ("AutoSumMax" → "Auto Sum Max"). */
function humanize(id: string): string {
  const words = id
    .replaceAll("_", " ")
    .replaceAll(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replaceAll(/([A-Z]+)([A-Z][a-z])/g, "$1 $2")
    .split(" ")
    .filter(Boolean);
  while (words.length > 1 && ["Excel", "Dropdown"].includes(words[words.length - 1] ?? "")) words.pop();
  return words.join(" ");
}

/** Mũi tên menu `Xxx_Dropdown` cùng chỉ về menu `Xxx`. */
function menuId(id: string | undefined): string | undefined {
  return id?.replace(/_Dropdown$/, "");
}

/** Cùng một nút trong bộ chọn: kịch bản ghi mũi tên thật trên Excel (`Xxx_Dropdown`), bộ chọn hiện menu `Xxx`. */
export function sameRibbonCommand(a: string, b: string): boolean {
  return menuId(a) === menuId(b);
}

function groupLabel(groupId: string): Label {
  const known = GROUP_LABELS[groupId];
  if (known) return known;
  if (groupId.startsWith("ContextMenu")) {
    const name = groupId.slice("ContextMenu".length);
    return CONTEXT_MENU_LABELS[name] ?? [humanize(name), humanize(name)];
  }
  if (groupId.startsWith("FilePage:")) return FILE_PAGES[groupId.slice(9)] ?? [groupId, groupId];
  const name = humanize(groupId.replace(/^Group/, ""));
  return [name, name];
}

interface Row {
  id: string;
  /** Thẻ hiển thị trong bảng chọn (có thể là thẻ gộp như "Tệp"). */
  view: string;
  /** Mã thẻ thật trong Excel, rỗng nếu không có. */
  tab: string;
  group: string;
  parent?: string;
  outer?: string;
  kind: string;
  nameEn?: string;
  verified: boolean;
}

type Place = Pick<Row, "view" | "tab" | "group">;

function offRibbonPlace(id: string): Place {
  if (/^File/.test(id)) return { view: FILE_TAB, tab: "", group: "FileCommands" };
  if (
    /^(OpenOptions|ApplicationOptionsDialog|PrivacyOptionsDialog|About|CheckForUpdates|OfficeFeedback)/.test(
      id,
    )
  ) {
    return { view: FILE_TAB, tab: "", group: "ExcelOptions" };
  }
  const rule = OFF_RIBBON_RULES.find(([pattern]) => pattern.test(id));
  return { view: OFF_RIBBON_TAB, tab: "", group: rule ? rule[1] : OTHER_GROUP };
}

function collectRows(catalog: RawCatalogShape): Row[] {
  const verified = new Set<string>();
  for (const batch of catalog.verified ?? []) {
    for (const item of batch.controls ?? []) verified.add(`${item.tab ?? ""}/${item.id}`);
  }
  const shownTabs = new Set(TABS.map(([id]) => id));
  const usable = (catalog.controls ?? []).filter(
    (c) => !SKIPPED_KINDS.has(c.kind ?? "") && !/^(TabSet|ContextMenu)/.test(c.id),
  );

  // Nhóm của từng mã trên từng thẻ, để xếp các dòng thiếu nhóm vào đúng chỗ.
  const groupOf = new Map<string, string>();
  for (const c of usable) {
    if (c.tab && c.group && !groupOf.has(`${c.tab}/${c.id}`)) groupOf.set(`${c.tab}/${c.id}`, c.group);
  }
  const existsOnTab = new Set(usable.filter((c) => c.tab).map((c) => `${c.tab}/${c.id}`));

  const rows = new Map<string, Row>();
  const placesOf = new Map<string, Place[]>();
  const add = (c: RawControl, place: Place) => {
    const parent = menuId(c.parent);
    const group = GROUP_ALIASES[place.group] ?? place.group;
    const key = `${place.view}/${group}/${parent ?? ""}/${c.id}`;
    const old = rows.get(key);
    const kind = c.kind ?? "button";
    rows.set(key, {
      id: c.id,
      view: place.view,
      tab: old?.tab || place.tab,
      group,
      parent,
      outer: menuId(c.outer_parent),
      kind: old?.kind && old.kind !== "button" ? old.kind : kind,
      nameEn: old?.nameEn ?? c.name_en,
      verified:
        Boolean(old?.verified) || verified.has(`${place.tab}/${c.id}`) || Boolean(c.uia_names?.length),
    });
    const list = placesOf.get(c.id) ?? [];
    if (!list.some((p) => p.view === place.view && p.group === group)) list.push({ ...place, group });
    placesOf.set(c.id, list);
  };

  const pending: RawControl[] = [];
  for (const c of usable) {
    const tab = c.tab;
    if (tab && c.id.endsWith("_Dropdown") && existsOnTab.has(`${tab}/${menuId(c.id) ?? ""}`)) continue;
    if (tab && tab in FILE_PAGES) {
      add(c, { view: FILE_TAB, tab, group: `FilePage:${tab}` });
    } else if (tab && shownTabs.has(tab)) {
      const parent = menuId(c.parent);
      const group =
        c.group ??
        groupOf.get(`${tab}/${c.id}`) ??
        (parent ? groupOf.get(`${tab}/${parent}`) : undefined) ??
        ORPHAN_GROUP[`${tab}/${c.id}`] ??
        OTHER_GROUP;
      add(c, { view: tab, tab, group });
    } else if (!tab && c.group?.startsWith("ContextMenu")) {
      add(c, { view: CONTEXT_MENU_TAB, tab: "", group: c.group });
    } else if (!tab) {
      pending.push(c);
    }
  }

  // Lệnh không ghi thẻ: nếu menu cha đã có chỗ thì treo vào đúng menu đó (lặp vì cha có thể cũng đang chờ).
  let queue = pending;
  for (let round = 0; round < MAX_DEPTH && queue.length > 0; round += 1) {
    const next: RawControl[] = [];
    for (const c of queue) {
      const parent = menuId(c.parent) ?? menuId(c.outer_parent);
      const places = parent ? placesOf.get(parent) : undefined;
      if (places) for (const place of places) add(c, place);
      else next.push(c);
    }
    if (next.length === queue.length) break;
    queue = next;
  }

  // Phần còn lại là "Commands Not in the Ribbon": mã đã có trên thẻ thì không lặp lại.
  const waiting = new Map(queue.map((c) => [c.id, c]));
  const rootOf = (c: RawControl): string => {
    let current = c;
    for (let depth = 0; depth < MAX_DEPTH; depth += 1) {
      const up = waiting.get(menuId(current.parent) ?? "");
      if (!up || up === current) break;
      current = up;
    }
    return current.id;
  };
  for (const c of queue) {
    if (!c.parent && placesOf.has(c.id)) continue;
    add(c, offRibbonPlace(rootOf(c)));
  }
  return [...rows.values()];
}

function buildGroupNodes(
  rows: Row[],
  namesVi: Record<string, string>,
): { nodes: RibbonNode[]; total: number } {
  const nodes = rows.map((row): RibbonNode => {
    const nameEn = row.nameEn ?? FALLBACK_EN_NAMES[row.id];
    const nameVi = namesVi[row.id] ?? FALLBACK_VI_NAMES[row.id];
    const generated = humanize(row.id);
    return {
      key: `${row.view}/${row.group}/${row.parent ?? ""}/${row.id}`,
      id: row.id,
      tab: row.tab,
      group: row.group,
      labelVi: nameVi ?? nameEn ?? generated,
      labelEn: nameEn ?? generated,
      hasVi: Boolean(nameVi),
      hasEn: Boolean(nameEn),
      kind: row.kind,
      verified: row.verified,
      children: [],
    };
  });

  const byId = new Map<string, RibbonNode>();
  nodes.forEach((node, index) => {
    const isRoot = !rows[index]?.parent;
    if (!byId.has(node.id) || isRoot) byId.set(node.id, node);
  });

  const parentOf = new Map<RibbonNode, RibbonNode>();
  const roots: RibbonNode[] = [];
  nodes.forEach((node, index) => {
    const row = rows[index];
    let parent: RibbonNode | undefined;
    for (const id of [row?.parent, row?.outer]) {
      const found = id ? byId.get(id) : undefined;
      if (found && found.id !== node.id) {
        parent = found;
        break;
      }
    }
    for (let up = parent, depth = 0; up; up = parentOf.get(up), depth += 1) {
      if (up === node || depth > MAX_DEPTH) {
        parent = undefined;
        break;
      }
    }
    if (parent) {
      parentOf.set(node, parent);
      parent.children.push(node);
    } else {
      roots.push(node);
    }
  });

  const sortTree = (list: RibbonNode[]) => {
    list.sort((a, b) => a.labelVi.localeCompare(b.labelVi, "vi"));
    for (const item of list) sortTree(item.children);
  };
  sortTree(roots);
  return { nodes: roots, total: nodes.length };
}

function buildTabs(): RibbonTab[] {
  const catalog = rawCatalog as RawCatalogShape;
  const namesVi = catalog.names_vi ?? {};
  const rows = collectRows(catalog);
  const labelOrder = Object.keys(GROUP_LABELS);
  const fileOrder = Object.keys(FILE_PAGES).map((tab) => `FilePage:${tab}`);
  const rank = (group: string) => {
    const index = [...fileOrder, ...labelOrder].indexOf(group);
    return group === OTHER_GROUP ? Number.MAX_SAFE_INTEGER : index < 0 ? labelOrder.length + 1000 : index;
  };

  const tabs: RibbonTab[] = [];
  for (const [tabId, category, vi, en] of TABS) {
    const part = rows.filter((row) => row.view === tabId);
    const groupIds = [...new Set(part.map((row) => row.group))].sort(
      (a, b) => rank(a) - rank(b) || groupLabel(a)[0].localeCompare(groupLabel(b)[0], "vi"),
    );
    // Trang Backstage "Trang chủ" có hai mã; gộp theo nhãn để không hiện hai nhóm trùng tên.
    const merged = new Map<string, { id: string; label: Label; rows: Row[] }>();
    for (const groupId of groupIds) {
      const label = groupLabel(groupId);
      const key = `${label[0]}|${label[1]}`;
      const entry = merged.get(key) ?? { id: groupId, label, rows: [] };
      entry.rows.push(...part.filter((row) => row.group === groupId));
      merged.set(key, entry);
    }
    const groups = [...merged.values()].map(({ id, label, rows: groupRows }) => ({
      id,
      labelVi: label[0],
      labelEn: label[1],
      ...buildGroupNodes(
        groupRows.map((row) => ({ ...row, group: id })),
        namesVi,
      ),
    }));
    if (groups.length === 0) continue;
    tabs.push({
      id: tabId,
      category,
      labelVi: vi,
      labelEn: en,
      groups,
      total: groups.reduce((sum, group) => sum + group.total, 0),
    });
  }
  return tabs;
}

/** Cây phân cấp Thẻ › Nhóm › Chức năng › Chức năng con, đúng theo bố cục Ribbon Excel. */
export const RIBBON_TABS: RibbonTab[] = buildTabs();

export const TAB_CATEGORY_LABELS: Record<RibbonTabCategory, Label> = {
  main: ["Thẻ chính", "Main tabs"],
  contextual: ["Thẻ ngữ cảnh (hiện khi chọn bảng, biểu đồ, ảnh...)", "Contextual tabs"],
  special: ["Chế độ đặc biệt", "Special modes"],
  context_menu: ["Menu chuột phải", "Right-click menus"],
  off_ribbon: ["Ngoài Ribbon", "Outside the Ribbon"],
};

export function ribbonLabel(item: { labelVi: string; labelEn: string }, lang: CatalogLanguage): string {
  return lang === "en" ? item.labelEn : item.labelVi;
}

export function findRibbonTab(tabId: string): RibbonTab | undefined {
  return RIBBON_TABS.find((tab) => tab.id === tabId);
}

/** Thẻ hiển thị chứa mã thẻ Excel (vd. TabInfo nằm trong thẻ gộp "Tệp"). */
export function viewTabFor(tab: string | undefined): string | undefined {
  if (!tab) return undefined;
  if (tab in FILE_PAGES) return FILE_TAB;
  return findRibbonTab(tab)?.id;
}

function matches(node: RibbonNode, q: string, lang: CatalogLanguage): boolean {
  const id = normalizeSearch(node.id);
  if (lang === "vi") return normalizeSearch(node.labelVi).includes(q) || id.includes(q);
  if (lang === "en") return normalizeSearch(node.labelEn).includes(q) || id.includes(q);
  return (
    normalizeSearch(node.labelVi).includes(q) || normalizeSearch(node.labelEn).includes(q) || id.includes(q)
  );
}

/** Tìm chức năng ở mọi cấp trong phạm vi thẻ/nhóm đã chọn (`"ALL"` là không lọc). */
export function searchRibbonCommands(
  query: string,
  tabFilter: string,
  groupFilter: string,
  lang: CatalogLanguage = "both",
  limit = 60,
): RibbonSearchHit[] {
  const q = normalizeSearch(query);
  const hits: RibbonSearchHit[] = [];
  for (const tab of RIBBON_TABS) {
    if (tabFilter !== "ALL" && tab.id !== tabFilter) continue;
    for (const group of tab.groups) {
      if (groupFilter !== "ALL" && group.id !== groupFilter) continue;
      const visit = (list: RibbonNode[], ancestors: RibbonNode[]) => {
        for (const node of list) {
          if (!q || matches(node, q, lang)) hits.push({ node, tab, group, ancestors });
          visit(node.children, [...ancestors, node]);
        }
      };
      visit(group.nodes, []);
    }
  }
  // Ưu tiên lệnh đã kiểm trên Excel thật, rồi đến thẻ chính, rồi đến lệnh ở cấp nông hơn.
  const weight = (h: RibbonSearchHit) =>
    (h.node.verified ? 0 : 100) + (h.tab.category === "main" ? 0 : 10) + h.ancestors.length;
  hits.sort((a, b) => weight(a) - weight(b));
  return hits.slice(0, limit);
}

/** Tìm vị trí đầy đủ của lệnh đang chọn (ưu tiên đúng thẻ Excel đã lưu). */
export function locateRibbonCommand(control: string, tab: string | undefined): RibbonSearchHit | undefined {
  if (!control) return undefined;
  const view = viewTabFor(tab);
  const hits = searchRibbonCommands("", view ?? "ALL", "ALL", "both", Number.MAX_SAFE_INTEGER).filter(
    (h) => sameRibbonCommand(h.node.id, control) && (!tab || h.node.tab === tab || !h.node.tab),
  );
  return hits.find((h) => h.ancestors.length === 0) ?? hits[0];
}
