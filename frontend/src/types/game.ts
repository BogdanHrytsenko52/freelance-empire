export type Money = string

export interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export type Specialization = 'frontend' | 'backend' | 'fullstack' | 'designer' | 'qa'
export type Level = 'junior' | 'middle' | 'senior'
export type ContractStatus = 'available' | 'negotiating' | 'accepted' | 'completed' | 'failed'
export type TaskStatus = 'todo' | 'in_progress' | 'done'
export type EventStatus = 'pending' | 'resolved' | 'expired'
export type EventKind = 'positive' | 'negative' | 'neutral'
export type TransactionType = 'contract_payment' | 'salary' | 'operating_expense' | 'penalty' | 'event_reward' | 'event_cost'|'loan_disbursement'|'loan_repayment'| 'loan_interest'
export type NotificationType = 'new_event' | 'project_completed' | 'deadline_soon' | 'payout' | 'penalty' | 'new_contract'

export interface Company {
  id: number
  name: string
  balance: Money
  reputation: number
  level: number
  completed_contracts: number
  created_at: string
}

export interface EmployeeSkill { skill: string; value: number }

export interface Employee {
  id: number
  name: string
  specialization: Specialization
  level: Level
  salary: Money
  productivity: number
  is_available: boolean
  availability?: 'available' | 'busy' | 'sick'
  hired_at: string
  skills: EmployeeSkill[]
}

export interface Candidate {
  id: number
  name: string
  specialization: Specialization
  level: Level
  skills: EmployeeSkill[]
  expected_salary: Money
  is_available: boolean
}

export interface Contract {
  id: number
  client: { name: string }
  title: string
  description: string
  budget: Money
  difficulty: number
  deadline: number
  requirements: string
  status: ContractStatus
  created_at: string
  accepted_at: string | null

  /** Лише в мок-режимі. На реальному беку для відкритих контрактів тривалість = deadline. */
  duration_days?: number | null
}

export interface ProjectTask {
  id: number
  title: string
  required_specialization: Specialization
  work_total: string | number
  work_done: string | number
  status: TaskStatus
  assignee_ids: number[]
}

export interface Project {
  id: number
  contract: Contract
  status: string
  progress?: DecimalValue
  quality?: DecimalValue
  deadline: number
  tasks: ProjectTask[]
  created_at?: string
  completed_at?: string | null
}

export interface Transaction {
  id: number
  amount: Money
  type: TransactionType
  description: string
  game_day: number
  created_at: string
}

export interface EventChoice { id: number; text: string }

export interface AppliedEventEffect {
  effect_type: string
  value: string
  description: string
}

export interface GameEvent {
  id: number
  title: string
  description: string
  kind: EventKind
  status: EventStatus
  choices: EventChoice[]
  created_at: string
  resolved_at: string | null
  chosen_option_id?: number | null
  applied_effects?: AppliedEventEffect[]
  outcome?: string[]
}

export interface EventChooseResponse {
  event: GameEvent
  effects: AppliedEventEffect[]
}

export interface AppNotification {
  id: number
  title: string
  text: string
  type: NotificationType
  is_read: boolean
  created_at: string
}

export interface LeaderboardEntry {
  place: number
  company_id: number
  name: string
  reputation: number
  balance: Money
  completed_contracts: number
}

export interface ChatMessage {
  id: number
  sender: 'player' | 'npc'
  text: string
  created_at: string
}

export interface ChatProposal {
  budget: Money
  deadline: number
}

export interface ChatState {
  messages: ChatMessage[]
  proposal: ChatProposal | null
  negotiations_left: number
  max_message_length: number
  fallback?: boolean
}

export type AcceptResult = Project

export interface SubmitResult {
  result: string
  quality: string
  quality_bonus: string
  penalty: string
  payout: Money
  reputation_change: number
  is_overdue: boolean
  new_level: number
  project?: Project
  message?: string
}

export interface FinanceDaily {
  game_day: number
  income: Money
  expenses: Money
  net: Money
}

// Відповідь GET /companies/me/finance/ (CompanyFinanceSummary в OpenAPI).
export interface FinanceSummary {
  balance: Money
  total_income: Money
  total_expenses: Money
  net_profit: Money
  daily_stats: FinanceDaily[]
}

export interface GameState {
  game_day: number
  company_game_day?: number
  last_processed_day?: number
  next_tick_at?: string
}

export type MarketCondition = 'recession' | 'stable' | 'growth' | 'boom'

export interface MarketSnapshot {
  id: number
  game_day: number
  condition: MarketCondition
  condition_display: string
  demand_index: string
  category_demand: Record<string, string>
  created_at: string
}

export interface ContractCompetitionResult {
  game_day: number
  contract_category: string
  market_condition: MarketCondition
  category_demand: string
  player_competitiveness: string
  best_rival_competitiveness: string
  estimated_win_probability_percent: string
  top_rivals: { id: number; name: string; score: string }[]
}

export interface CompetitorCompany {
  id: number
  name: string
  specialization: Specialization
  specialization_display: string
  balance: Money
  reputation: number
  level: number
  completed_contracts: number
  is_active: boolean
}

export type LoanStatus = 'active' | 'paid_off' | 'overdue' | 'defaulted'
export type PaymentStatus = 'pending' | 'paid' | 'overdue'

export interface LoanPayment {
  id: number
  installment_number: number
  scheduled_game_day: number
  amount: Money
  penalty_amount: Money
  status: PaymentStatus
  paid_at: string | null
}

export interface Loan {
  id: number
  principal_amount: Money
  interest_rate: string
  total_payable: Money
  remaining_balance: Money
  term_days: number
  daily_payment: Money
  issued_game_day: number
  due_game_day: number
  overdue_days_count: number
  status: LoanStatus
  payments: LoanPayment[]
}

export interface LoanEligibility {
  credit_score: number
  max_loan_amount: Money
}

export type StabilityRating = 'stable' | 'moderate' | 'critical'

export interface CompanyAnalytics {
  financial_summary: {
    current_balance: Money
    period_income: Money
    period_expenses: Money
    net_profit: Money
    profit_margin_percent: string
    total_debt: Money
  }
  forecast: {
    forecast_days: number
    projected_daily_profit: Money
    projected_total_profit: Money
    projected_end_balance: Money
  }
  stability: {
    rating: StabilityRating
    credit_score: number
    debt_to_balance_ratio: string
  }
  competitor_benchmark: {
    market_rank_by_reputation: number
    player_balance: Money
    npc_avg_balance: Money
    player_reputation: number
    npc_avg_reputation: number
    player_completed_contracts: number
    npc_avg_completed_contracts: number
  }
}

export type DecimalValue = string | number

export type LoanTier = 'micro' | 'business' | 'investment'

export interface LoanOffer {
  tier: LoanTier
  title: string
  amount: DecimalValue
  term_days: number
  interest_rate: DecimalValue
  daily_payment: DecimalValue
  required_level: number
  is_available: boolean
}

export interface ActiveLoan {
  id: number
  tier: LoanTier
  title?: string
  principal: DecimalValue
  remaining_debt: DecimalValue
  interest_rate: DecimalValue
  daily_payment: DecimalValue
  due_day: number
  taken_day?: number
  status?: 'active' | 'repaid' | 'overdue' | string
}

export interface LoansResponse {
  offers: LoanOffer[]
  active_loan: ActiveLoan | null
}
