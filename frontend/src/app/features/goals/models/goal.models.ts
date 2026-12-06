export type GoalStatus = 'active' | 'completed' | 'archived';

export interface GoalProgress {
  done: number;
  total: number;
}

export interface GoalItem {
  id: string;
  title: string;
  notes: string | null;
  order_index: number;
  is_done: boolean;
  done_at: string | null;
  reward_title: string | null;
  reward_claimed_at: string | null;
}

export interface LinkedBrief {
  id: string;
  name: string;
}

export interface Goal {
  id: string;
  title: string;
  description: string | null;
  status: GoalStatus;
  target_date: string | null;
  completed_at: string | null;
  reward_title: string | null;
  reward_notes: string | null;
  reward_claimed_at: string | null;
  progress: GoalProgress;
  items: GoalItem[];
  habits: LinkedBrief[];
  routines: LinkedBrief[];
  created_at: string;
  updated_at: string;
}

export interface GoalListItem {
  id: string;
  title: string;
  status: GoalStatus;
  target_date: string | null;
  reward_title: string | null;
  reward_claimed_at: string | null;
  progress: GoalProgress;
  updated_at: string;
}

export interface GoalCreate {
  title: string;
  description?: string | null;
  target_date?: string | null;
  reward_title?: string | null;
  reward_notes?: string | null;
}

export interface GoalUpdate extends Partial<GoalCreate> {
  status?: GoalStatus;
  reward_claimed?: boolean;
}

export interface GoalItemCreate {
  title: string;
  notes?: string | null;
  reward_title?: string | null;
}

export interface GoalItemUpdate extends Partial<GoalItemCreate> {
  is_done?: boolean;
  reward_claimed?: boolean;
}

export type GoalLinkKind = 'habits' | 'routines';
