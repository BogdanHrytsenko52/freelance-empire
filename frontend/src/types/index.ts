export * from './game'

export interface ApiError {
  message: string
  status?: number
  details?: unknown
}

export type Role = 'player' | 'moderator' | 'admin'

export interface User {
  id: number
  username: string
  email: string
  role: Role
  date_joined: string
  is_active: boolean
}

export interface TokenPair {
  access: string
  refresh: string
}

export interface LoginPayload {
  username: string
  password: string
}

export interface RegisterPayload {
  username: string
  email: string
  password: string
  password_confirm: string
}
