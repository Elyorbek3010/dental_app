export type TicketStatus =
  | 'WAITING'
  | 'CALLED'
  | 'SERVING'
  | 'COMPLETED'
  | 'SKIPPED'
  | 'CANCELLED';

export type TicketSource = 'ONLINE' | 'WALK_IN';

export type CheckInMethod = 'QR' | 'RECEPTION' | 'WALK_IN';

export type SmartCallMode = 'MANUAL' | 'AUTOMATIC';

export type ShiftStatus = 'OPEN' | 'CLOSING' | 'FINISHED';

export interface Doctor {
  id: number;
  clinic_id: number;
  specialization_id: number;
  full_name: string;
  room_number: string | null;
  is_active: boolean;
}

export interface Specialization {
  id: number;
  clinic_id: number;
  name: string;
}

export interface ReceptionQueueDoctor {
  id: number;
  full_name: string;
  room_number: string | null;
}

export interface ReceptionQueueSpecialization {
  id: number;
  name: string;
}

export interface ReceptionQueueOverview {
  queue_id: number;
  queue_date: string;
  is_paused: boolean;
  is_active: boolean;
  smart_call_mode: SmartCallMode;
  shift_status: ShiftStatus;
  started_at?: string | null;
  ended_at?: string | null;
  doctor: ReceptionQueueDoctor;
  specialization: ReceptionQueueSpecialization;
  waiting_count: number;
  called_count: number;
  serving_count: number;
  completed_count: number;
  skipped_count?: number;
  cancelled_count?: number;
}

export interface QueueTicket {
  id: number;
  queue_id: number;
  patient_id: number | null;
  ticket_number: number;
  queue_position: number;
  patient_name: string;
  patient_phone: string | null;
  source: TicketSource;
  status: TicketStatus;
  created_at: string;
  checked_in_at: string | null;
  check_in_method: CheckInMethod | null;
  missed_turns: number;
  called_at?: string | null;
  call_deadline_at?: string | null;
  paused_remaining_seconds?: number | null;
  server_time?: string | null;
}

export interface CompleteQueueTicketResponse extends QueueTicket {
  auto_called_ticket?: QueueTicket | null;
  created_visit_id?: number | null;
}

export interface WalkInPatientCreate {
  patient_name: string;
  patient_phone?: string | null;
}

export interface QueueCreateRequest {
  doctor_id: number;
  queue_date?: string | null;
  idempotent?: boolean;
}

export interface QueueResponse {
  id: number;
  doctor_id: number;
  queue_date: string;
  is_paused: boolean;
  is_active: boolean;
  smart_call_mode: SmartCallMode;
  shift_status: ShiftStatus;
  started_at?: string | null;
  ended_at?: string | null;
}

export interface CheckInQRResponse {
  token: string;
  expires_in_seconds: number;
}
