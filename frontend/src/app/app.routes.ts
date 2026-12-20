import { Routes } from '@angular/router';
import { authGuard, guestGuard } from './core/guards/auth.guard';
import { defaultHomeRedirect } from './core/guards/default-home.guard';
import { registrationUnlockGuard } from './core/guards/registration-unlock.guard';

export const routes: Routes = [
  {
    path: 'offline',
    loadComponent: () =>
      import('./features/offline/offline-page.component').then((m) => m.OfflinePageComponent),
  },
  {
    path: 'connect/chatgpt',
    loadComponent: () =>
      import('./features/integrations/components/chatgpt-consent.component').then((m) => m.ChatGPTConsentComponent),
  },
  {
    path: 'login',
    loadComponent: () => import('./features/auth/login.component').then((m) => m.LoginComponent),
    canActivate: [guestGuard],
  },
  {
    path: 'register-access',
    loadComponent: () =>
      import('./features/auth/registration-gate.component').then((m) => m.RegistrationGateComponent),
  },
  {
    path: 'register',
    loadComponent: () => import('./features/auth/register.component').then((m) => m.RegisterComponent),
    canActivate: [guestGuard, registrationUnlockGuard],
  },
  {
    path: 'add-new-user',
    loadComponent: () =>
      import('./features/auth/add-new-user.component').then((m) => m.AddNewUserComponent),
    canActivate: [registrationUnlockGuard],
  },
  {
    path: 'explore',
    loadChildren: () => import('./features/explore/explore.routes').then((m) => m.EXPLORE_ROUTES),
  },
  {
    // Public Split Bills group page: same URL for guests and signed-in users (no authGuard, no exploreGuard).
    path: 's/:code',
    loadComponent: () =>
      import('./features/splits/pages/split-group-page.component').then((m) => m.SplitGroupPageComponent),
  },
  {
    // Public shared trip planner: a separate friendly app for friends (no LifeOS login, own scoped design).
    path: 't/:code',
    loadComponent: () =>
      import('./features/travel/planner/planner-page.component').then((m) => m.PlannerPageComponent),
    canDeactivate: [(page: { canLeave(): boolean }) => page.canLeave()],
  },
  {
    path: '',
    loadComponent: () =>
      import('./shared/layout/app-shell.component').then((m) => m.AppShellComponent),
    canActivate: [authGuard],
    children: [
      { path: '', pathMatch: 'full', redirectTo: defaultHomeRedirect },
      {
        path: 'profile',
        loadComponent: () =>
          import('./features/settings/settings-fragment-redirect.component').then(
            (m) => m.SettingsFragmentRedirectComponent,
          ),
        data: { fragment: 'profile' },
      },
      {
        path: 'password',
        loadComponent: () =>
          import('./features/settings/settings-fragment-redirect.component').then(
            (m) => m.SettingsFragmentRedirectComponent,
          ),
        data: { fragment: 'password' },
      },
      {
        path: 'sidebar',
        loadComponent: () =>
          import('./features/settings/settings-fragment-redirect.component').then(
            (m) => m.SettingsFragmentRedirectComponent,
          ),
        data: { fragment: 'sidebar' },
      },
      {
        path: 'tasks',
        loadComponent: () =>
          import('./features/tasks/tasks-list.component').then((m) => m.TasksListComponent),
      },
      {
        path: 'tasks/new',
        loadComponent: () =>
          import('./features/tasks/task-form.component').then((m) => m.TaskFormComponent),
      },
      {
        path: 'tasks/:id/edit',
        loadComponent: () =>
          import('./features/tasks/task-form.component').then((m) => m.TaskFormComponent),
      },
      {
        path: 'tasks/:id',
        loadComponent: () =>
          import('./features/tasks/task-detail.component').then((m) => m.TaskDetailComponent),
      },
      {
        path: 'habits',
        loadComponent: () =>
          import('./features/habits/habits-list.component').then((m) => m.HabitsListComponent),
      },
      {
        path: 'habits/new',
        loadComponent: () =>
          import('./features/habits/habit-form.component').then((m) => m.HabitFormComponent),
      },
      {
        path: 'habits/:id/edit',
        loadComponent: () =>
          import('./features/habits/habit-form.component').then((m) => m.HabitFormComponent),
      },
      {
        path: 'habits/:id',
        loadComponent: () =>
          import('./features/habits/habit-detail.component').then((m) => m.HabitDetailComponent),
      },
      {
        path: 'goals',
        loadComponent: () =>
          import('./features/goals/goals-list.component').then((m) => m.GoalsListComponent),
      },
      {
        path: 'goals/new',
        loadComponent: () =>
          import('./features/goals/goal-form.component').then((m) => m.GoalFormComponent),
      },
      {
        path: 'goals/:id/edit',
        loadComponent: () =>
          import('./features/goals/goal-form.component').then((m) => m.GoalFormComponent),
      },
      {
        path: 'goals/:id',
        loadComponent: () =>
          import('./features/goals/goal-detail.component').then((m) => m.GoalDetailComponent),
      },
      {
        path: 'running/new',
        loadComponent: () =>
          import('./features/running/run-form.component').then((m) => m.RunFormComponent),
      },
      {
        path: 'running/races/new',
        loadComponent: () =>
          import('./features/running/race-event-form.component').then((m) => m.RaceEventFormComponent),
      },
      {
        path: 'running/races/:id/edit',
        loadComponent: () =>
          import('./features/running/race-event-form.component').then((m) => m.RaceEventFormComponent),
      },
      {
        path: 'running/races/:id',
        loadComponent: () =>
          import('./features/running/race-event-detail.component').then((m) => m.RaceEventDetailComponent),
      },
      {
        path: 'running/:id/edit',
        loadComponent: () =>
          import('./features/running/run-form.component').then((m) => m.RunFormComponent),
      },
      {
        path: 'running/:id',
        loadComponent: () =>
          import('./features/running/run-detail.component').then((m) => m.RunDetailComponent),
      },
      {
        path: 'running',
        pathMatch: 'full',
        loadComponent: () =>
          import('./features/running/running-list.component').then((m) => m.RunningListComponent),
      },
      {
        path: 'health',
        loadComponent: () =>
          import('./features/health/health-page.component').then((m) => m.HealthPageComponent),
      },
      {
        path: 'calendar',
        loadComponent: () =>
          import('./features/calendar/calendar-list.component').then((m) => m.CalendarListComponent),
      },
      {
        path: 'calendar/new',
        loadComponent: () =>
          import('./features/calendar/event-form.component').then((m) => m.EventFormComponent),
      },
      {
        path: 'calendar/:id/edit',
        loadComponent: () =>
          import('./features/calendar/event-form.component').then((m) => m.EventFormComponent),
      },
      {
        path: 'calendar/:id',
        loadComponent: () =>
          import('./features/calendar/event-detail.component').then((m) => m.EventDetailComponent),
      },
      {
        path: 'timeline',
        loadComponent: () =>
          import('./features/timeline/timeline-page.component').then((m) => m.TimelinePageComponent),
      },
      {
        path: 'routines',
        loadComponent: () =>
          import('./features/routines/routines-list.component').then((m) => m.RoutinesListComponent),
      },
      {
        path: 'routines/new',
        loadComponent: () =>
          import('./features/routines/routine-form.component').then((m) => m.RoutineFormComponent),
      },
      {
        path: 'routines/:id/edit',
        loadComponent: () =>
          import('./features/routines/routine-form.component').then((m) => m.RoutineFormComponent),
      },
      {
        path: 'routines/:id',
        loadComponent: () =>
          import('./features/routines/routine-detail.component').then((m) => m.RoutineDetailComponent),
      },
      {
        path: 'journal',
        loadComponent: () =>
          import('./features/journal/journal-list.component').then((m) => m.JournalListComponent),
      },
      {
        path: 'journal/new',
        loadComponent: () =>
          import('./features/journal/journal-form.component').then((m) => m.JournalFormComponent),
      },
      {
        path: 'journal/:id/edit',
        loadComponent: () =>
          import('./features/journal/journal-form.component').then((m) => m.JournalFormComponent),
      },
      {
        path: 'journal/:id',
        loadComponent: () =>
          import('./features/journal/journal-detail.component').then((m) => m.JournalDetailComponent),
      },
      {
        path: 'mood',
        loadComponent: () =>
          import('./features/mood/mood-page.component').then((m) => m.MoodPageComponent),
      },
      {
        path: 'communication',
        loadComponent: () =>
          import('./features/communication/communication-hub.component').then((m) => m.CommunicationHubComponent),
      },
      {
        path: 'communication/vocabulary/:id',
        loadComponent: () =>
          import('./features/communication/vocabulary/vocabulary-detail.component').then(
            (m) => m.VocabularyDetailComponent,
          ),
      },
      {
        path: 'communication/writing/new',
        loadComponent: () =>
          import('./features/communication/writing-form.component').then((m) => m.WritingFormComponent),
      },
      {
        path: 'communication/writing/:id/edit',
        loadComponent: () =>
          import('./features/communication/writing-form.component').then((m) => m.WritingFormComponent),
      },
      {
        path: 'communication/writing/:id',
        loadComponent: () =>
          import('./features/communication/writing-detail.component').then((m) => m.WritingDetailComponent),
      },
      {
        path: 'communication/speaking/new',
        loadComponent: () =>
          import('./features/communication/speaking-form.component').then((m) => m.SpeakingFormComponent),
      },
      {
        path: 'communication/speaking/:id/edit',
        loadComponent: () =>
          import('./features/communication/speaking-form.component').then((m) => m.SpeakingFormComponent),
      },
      {
        path: 'communication/speaking/:id',
        loadComponent: () =>
          import('./features/communication/speaking-detail.component').then((m) => m.SpeakingDetailComponent),
      },
      {
        path: 'qa',
        loadComponent: () => import('./features/qa/qa-list.component').then((m) => m.QAListComponent),
      },
      {
        path: 'qa/new',
        loadComponent: () => import('./features/qa/qa-form.component').then((m) => m.QAFormComponent),
      },
      {
        path: 'qa/:id/edit',
        loadComponent: () => import('./features/qa/qa-form.component').then((m) => m.QAFormComponent),
      },
      {
        path: 'qa/:id',
        loadComponent: () => import('./features/qa/qa-detail.component').then((m) => m.QADetailComponent),
      },
      {
        path: 'knowledge',
        loadComponent: () =>
          import('./features/knowledge-notes/knowledge-notes-list.component').then(
            (m) => m.KnowledgeNotesListComponent,
          ),
      },
      {
        path: 'knowledge/:id',
        loadComponent: () =>
          import('./features/knowledge-notes/knowledge-subject.component').then(
            (m) => m.KnowledgeSubjectComponent,
          ),
      },
      {
        path: 'wishlist',
        pathMatch: 'full',
        loadComponent: () =>
          import('./features/wishlist/wishlist-list.component').then((m) => m.WishlistListComponent),
      },
      {
        path: 'wishlist/new',
        loadComponent: () =>
          import('./features/wishlist/wishlist-form.component').then((m) => m.WishlistFormComponent),
      },
      {
        path: 'wishlist/:id/edit',
        loadComponent: () =>
          import('./features/wishlist/wishlist-form.component').then((m) => m.WishlistFormComponent),
      },
      {
        path: 'wishlist/:id',
        loadComponent: () =>
          import('./features/wishlist/wishlist-detail.component').then((m) => m.WishlistDetailComponent),
      },
      {
        path: 'jobs',
        pathMatch: 'full',
        loadComponent: () =>
          import('./features/jobs/jobs-list.component').then((m) => m.JobsListComponent),
      },
      {
        path: 'jobs/new',
        loadComponent: () =>
          import('./features/jobs/job-form.component').then((m) => m.JobFormComponent),
      },
      {
        path: 'jobs/:id/edit',
        loadComponent: () =>
          import('./features/jobs/job-form.component').then((m) => m.JobFormComponent),
      },
      {
        path: 'travel',
        loadChildren: () => import('./features/travel/travel.routes').then((m) => m.TRAVEL_ROUTES),
      },
      {
        path: 'notes',
        loadComponent: () =>
          import('./features/sticky-notes/sticky-notes-page.component').then((m) => m.StickyNotesPageComponent),
      },
      {
        path: 'planner',
        loadComponent: () =>
          import('./features/planner/planner-workspace.component').then((m) => m.PlannerWorkspaceComponent),
        canDeactivate: [(page: { canLeave(): Promise<boolean> }) => page.canLeave()],
      },
      {
        path: 'news',
        loadChildren: () => import('./features/news/news.routes').then((m) => m.NEWS_ROUTES),
      },
      {
        path: 'dsa',
        loadChildren: () => import('./features/dsa/dsa.routes').then((m) => m.DSA_ROUTES),
      },
      {
        path: 'search',
        loadComponent: () =>
          import('./features/search/search-page.component').then((m) => m.SearchPageComponent),
      },
      {
        path: 'developer',
        loadChildren: () =>
          import('./features/developer/developer.routes').then((m) => m.DEVELOPER_ROUTES),
      },
      {
        path: 'notifications',
        loadComponent: () =>
          import('./features/notifications/notifications-page.component').then(
            (m) => m.NotificationsPageComponent,
          ),
      },
      {
        path: 'export',
        loadComponent: () =>
          import('./features/settings/settings-fragment-redirect.component').then(
            (m) => m.SettingsFragmentRedirectComponent,
          ),
        data: { fragment: 'export' },
      },
      {
        path: 'settings',
        loadComponent: () =>
          import('./features/settings/settings-hub.component').then((m) => m.SettingsHubComponent),
      },
      {
        path: 'assistant',
        loadComponent: () =>
          import('./features/assistant/assistant-page.component').then((m) => m.AssistantPageComponent),
      },
      {
        path: 'files',
        redirectTo: 'documents?tab=library',
        pathMatch: 'full',
      },
      {
        path: 'documents',
        loadComponent: () =>
          import('./features/documents/documents-hub.component').then((m) => m.DocumentsHubComponent),
      },
      {
        path: 'finance',
        loadComponent: () =>
          import('./features/finance/finance-page.component').then((m) => m.FinancePageComponent),
      },
      {
        path: 'splits',
        loadChildren: () => import('./features/splits/splits.routes').then((m) => m.SPLITS_ROUTES),
      },
      {
        path: 'analytics/dashboard',
        loadComponent: () =>
          import('./features/analytics-dashboard/analytics-dashboard-hub.component').then(
            (m) => m.AnalyticsDashboardHubComponent,
          ),
      },
      {
        path: 'memory',
        loadComponent: () =>
          import('./features/memory/memory-page.component').then((m) => m.MemoryPageComponent),
      },
      {
        path: 'ocr',
        redirectTo: 'documents?tab=scan',
        pathMatch: 'full',
      },
      {
        path: 'integrations',
        loadComponent: () =>
          import('./features/integrations/integrations-page.component').then((m) => m.IntegrationsPageComponent),
      },
    ],
  },
  { path: '**', redirectTo: defaultHomeRedirect },
];
