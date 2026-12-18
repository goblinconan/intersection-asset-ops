export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface UserProfile {
  subject: string;
  username: string;
  display_name: string;
  email: string | null;
  roles: string[];
  expires_at: number;
}

export interface DomainRef {
  id: string;
  code: string;
  name: string;
}

export interface IntersectionRef {
  id: string;
  code: string;
  name: string;
  status?: string;
}

export interface VlanRef {
  id: string;
  vlan_id: number;
  vlan_name: string;
  status: string;
  locked: boolean;
}

export interface PoolRef {
  id: string;
  code: string;
  cidr: string;
}

export interface Options {
  network_domains: Array<DomainRef & { status: string }>;
  device_types: Array<{
    id: string;
    code: string;
    name: string;
    category: string;
    sort_order: number;
  }>;
  regions: Array<{ id: string; code: string; name: string; level: number; status: string }>;
  pools: Array<{
    id: string;
    code: string;
    name: string;
    cidr: string;
    prefix_length: number;
    status: string;
    network_domain_id: string;
  }>;
  intersections: Array<{
    id: string;
    code: string;
    name: string;
    status: string;
    region_id: string | null;
  }>;
}

export interface RegionRef {
  id: string;
  code: string;
  name: string;
  level: number;
}

export interface IntersectionSummary {
  id: string;
  code: string;
  name: string;
  status: string;
  longitude: number | null;
  latitude: number | null;
  description: string | null;
  region: RegionRef | null;
  network_count: number;
  subnet_count: number;
  device_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface SubnetSummary {
  id: string;
  subnet_code: string | null;
  cidr: string;
  network_address: string;
  subnet_mask: string;
  prefix_length: number;
  gateway_ip: string;
  broadcast_address: string;
  usable_start: string;
  usable_end: string;
  subnet_type: string;
  subnet_sequence: number;
  status: string;
  total_addresses: number;
  usable_count: number;
  allocated_count: number;
  reserved_count: number;
  remaining_capacity: number;
  utilization: number;
  description: string | null;
  created_by: string | null;
  created_at: string | null;
  updated_at: string | null;
  intersection: IntersectionRef | null;
  network: { id: string; status: string } | null;
  network_domain: DomainRef | null;
  vlan: VlanRef | null;
  pool: PoolRef | null;
}

export interface IntersectionNetwork {
  id: string;
  status: string;
  description: string | null;
  network_domain: DomainRef;
  vlan: VlanRef;
  subnets: SubnetSummary[];
}

export interface DeviceSummary {
  id: string;
  device_code: string;
  device_name: string;
  status: string;
  manufacturer: string | null;
  model: string | null;
  serial_number: string | null;
  mac_address: string | null;
  description: string | null;
  device_type: { id: string; code: string; name: string; category?: string } | null;
  intersection: IntersectionRef | null;
  ip_address: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface IntersectionDetail {
  id: string;
  code: string;
  name: string;
  status: string;
  longitude: number | null;
  latitude: number | null;
  description: string | null;
  region: RegionRef | null;
  networks: IntersectionNetwork[];
  devices: DeviceSummary[];
  device_summary: { total: number; by_status: Record<string, number> };
  created_at: string | null;
  updated_at: string | null;
}

export interface PoolSummary {
  id: string;
  code: string;
  name: string;
  cidr: string;
  prefix_length: number;
  address_family: number;
  status: string;
  description: string | null;
  network_domain: DomainRef | null;
  subnet_count: number;
  total_capacity: number;
  used_addresses: number;
  remaining_addresses: number;
  utilization: number;
  created_at: string | null;
  updated_at: string | null;
  subnets?: SubnetSummary[];
}

export interface VlanSummary {
  id: string;
  vlan_id: number;
  vlan_name: string;
  status: string;
  locked: boolean;
  description: string | null;
  network_domain: DomainRef | null;
  intersection: IntersectionRef | null;
  network_status: string | null;
  subnet_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface IpReservation {
  id: string;
  ip_address: string;
  reason: string;
  status: string;
  created_by: string | null;
  created_at: string | null;
}

export interface DeviceBinding {
  id: string;
  device: { id: string; device_code: string; device_name: string; status: string };
  ip_address: string | null;
  binding_status: string;
  valid_from: string | null;
  valid_to: string | null;
  created_by: string | null;
  change_reason: string | null;
}

export interface SubnetDetail extends SubnetSummary {
  reservations: IpReservation[];
  device_bindings: DeviceBinding[];
}

export interface DeviceDetail extends DeviceSummary {
  bindings: DeviceBindingRecord[];
}

export interface DeviceBindingRecord {
  id: string;
  ip_address: string | null;
  binding_status: string;
  subnet?: { id: string; cidr: string; subnet_code: string | null };
  device?: { id: string; device_code: string; device_name: string; status: string };
  valid_from: string | null;
  valid_to: string | null;
  created_by: string | null;
  change_reason: string | null;
}

export interface BindingMutationResult {
  binding: DeviceBindingRecord;
  released: Array<{ id: string; ip_address: string | null }>;
  subnet: {
    id: string;
    cidr: string;
    allocated_count: number;
    remaining_capacity: number;
  } | null;
}

export interface ReservationMutationResult {
  reservation: IpReservation & { subnet_id: string };
  subnet: {
    id: string;
    cidr: string;
    reserved_count?: number;
    allocated_count?: number;
    remaining_capacity: number;
  };
}

export interface AuditLogItem {
  id: number;
  operator_id: string | null;
  operator_name: string | null;
  operation_type: string;
  business_type: string;
  business_id: string;
  old_value: unknown;
  new_value: unknown;
  operation_reason: string | null;
  client_ip: string | null;
  request_id: string | null;
  created_at: string | null;
}

export interface SystemConfigItem {
  key: string;
  value: unknown;
  value_type: string;
  group_name: string;
  description: string | null;
  editable: boolean;
  updated_by: string | null;
  updated_at: string | null;
}

export interface BackupRecordItem {
  id: string;
  backup_type: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  size_bytes: number | null;
  storage_path: string | null;
  checksum: string | null;
  retention_until: string | null;
  message: string | null;
  triggered_by: string | null;
}

export type ChangeRequestType = "IP_CHANGE" | "SUB_EXPANSION" | "VLAN_ADJUST" | "DEVICE_OFFLINE";

export interface ChangeRequestItem {
  id: string;
  request_no: string;
  request_type: ChangeRequestType;
  target_type: string;
  target_id: string | null;
  before_value: unknown;
  after_value: unknown;
  status: string;
  reason: string;
  applicant: { id: string; name: string | null } | null;
  reviewer: { id: string; name: string | null } | null;
  reviewed_at: string | null;
  review_comment: string | null;
  cancel_reason: string | null;
  implemented_at: string | null;
  implementation_note: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface SearchResult {
  query: string;
  intersections: Array<{ id: string; code: string; name: string; status: string }>;
  subnets: Array<{
    id: string;
    subnet_code: string | null;
    cidr: string;
    gateway_ip: string;
    subnet_type: string;
    status: string;
    intersection: IntersectionRef;
    vlan_id: number;
    network_status: string;
  }>;
  devices: Array<{
    id: string;
    device_code: string;
    device_name: string;
    status: string;
    device_type: { id: string; code: string; name: string } | null;
    intersection: IntersectionRef;
    ip_address: string | null;
  }>;
  ip_bindings: Array<{
    id: string;
    ip_address: string | null;
    binding_status: string;
    device: { id: string; device_code: string; device_name: string; status: string };
    intersection: IntersectionRef;
    subnet: { id: string; cidr: string; subnet_code: string | null };
  }>;
}

export interface DashboardSummary {
  intersections: { total: number; by_status: Record<string, number> };
  networks: { total: number; by_status: Record<string, number> };
  subnets: { total: number; by_status: Record<string, number>; by_type: Record<string, number> };
  devices: { total: number; by_status: Record<string, number> };
  vlans: { total: number; by_status: Record<string, number> };
  pools: { total: number; by_status: Record<string, number>; top_usage: PoolSummary[] };
  recent_subnets: Array<{
    id: string;
    subnet_code: string | null;
    cidr: string;
    subnet_type: string;
    status: string;
    created_at: string | null;
    intersection: IntersectionRef;
  }>;
}

export interface SubnetDetails {
  cidr: string;
  network_address: string;
  subnet_mask: string;
  prefix_length: number;
  gateway_ip: string;
  broadcast_address: string;
  usable_start: string;
  usable_end: string;
  total_addresses: number;
  usable_count: number;
  device_capacity: number;
}

export interface PoolUsage {
  total_addresses: number;
  used_addresses: number;
  free_addresses: number;
  utilization: number;
  largest_free_cidr: string | null;
  largest_free_addresses: number;
  recommendation: string;
}

export interface PlanRequest {
  intersection_id: string;
  network_domain_id: string;
  pool_id: string;
  device_count?: number;
  device_counts?: Record<string, number>;
  growth_rate?: number | null;
  reserved_count: number;
  vlan_mode: "AUTO" | "EXPLICIT";
  vlan_id?: number | null;
}

export interface PlanPreview {
  intersection: { id: string; code: string; name: string };
  network_domain: { id: string; code: string; name: string };
  pool: PoolRef;
  vlan: { mode: string; vlan_id: number; is_new: boolean };
  planning: {
    device_count: number;
    growth_rate: number;
    expected_devices: number;
    reserved_count: number;
    prefix_length: number;
    device_capacity: number;
  };
  subnet: SubnetDetails;
  pool_usage: PoolUsage;
  warnings: string[];
  created?: {
    network_id: string;
    vlan_id: string;
    vlan_number: number;
    subnet_id: string;
    subnet_code: string | null;
  };
}

export interface SupplementPlan {
  network_id: string;
  pool: PoolRef;
  vlan: { vlan_id: number; inherited: boolean };
  subnet: SubnetDetails;
  subnet_code: string;
  sequence: number;
  planning: {
    device_count: number;
    remaining_capacity: number;
    additional_devices: number;
    growth_rate: number;
  };
  anchor_subnet_id: string;
  dry_run?: boolean;
  created?: { subnet_id: string; subnet_code: string | null; status: string };
}

export interface ActivationResult {
  subnet_id: string;
  status: string;
  network_id: string | null;
  network_status: string | null;
}

export type ImportMode = "CREATE" | "UPDATE" | "INCREMENTAL";

export interface ImportSectionSummary {
  sheet: string;
  rows: number;
  valid: number;
  create: number;
  update: number;
  errors: number;
  warnings: number;
}

export interface ImportIssue {
  id: string;
  sheet_name: string;
  row_number: number;
  column_name: string | null;
  severity: "ERROR" | "WARNING";
  error_code: string;
  message: string;
  raw_value: string | null;
}

export interface ImportJobSummary {
  id: string;
  job_no: string;
  file_name: string;
  file_size: number;
  mode: ImportMode;
  status: string;
  total_rows: number;
  valid_rows: number;
  warning_rows: number;
  error_rows: number;
  message: string | null;
  created_by: string | null;
  finished_at: string | null;
  created_at: string | null;
  can_commit: boolean;
}

export interface ImportJobDetail extends ImportJobSummary {
  sections: {
    intersections?: ImportSectionSummary;
    devices?: ImportSectionSummary;
  };
  started_at: string | null;
  updated_at: string | null;
  error_total: number;
  errors: ImportIssue[];
}
