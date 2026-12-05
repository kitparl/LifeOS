import { CdkDragDrop } from '@angular/cdk/drag-drop';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { ActivatedRoute, provideRouter } from '@angular/router';
import { BreakpointObserver } from '@angular/cdk/layout';
import { of } from 'rxjs';
import { KnowledgeSubjectComponent } from './knowledge-subject.component';
import { isSectionComplete, resolveDefaultSection, stripFileMarkdown } from './knowledge-notes.utils';
import { KnowledgeNotesService } from './services/knowledge-notes.service';
import { FilesService } from '../files/services/files.service';
import { ConfirmService } from '../../shared/confirm/confirm.service';
import { IntegrationsService } from '../integrations/services/integrations.service';
import {
  KnowledgeChapter,
  KnowledgeSection,
  KnowledgeSubjectDetail,
} from './models/knowledge-notes.models';

const now = new Date().toISOString();
const subject: KnowledgeSubjectDetail = {
  id: 'sub1',
  title: 'System Design',
  description: null,
  icon: null,
  order_index: 0,
  created_at: now,
  updated_at: now,
  chapters: [
    {
      id: 'c1',
      subject_id: 'sub1',
      title: 'First',
      order_index: 0,
      sections: [
        {
          id: 's1',
          revision: 1,
          chapter_id: 'c1',
          title: 'Test',
          content: 'hello',
          order_index: 0,
          created_at: now,
          updated_at: now,
        },
      ],
    },
    {
      id: 'c2',
      subject_id: 'sub1',
      title: 'Second',
      order_index: 1,
      sections: [],
    },
  ],
};

describe('KnowledgeSubjectComponent', () => {
  let fixture: ComponentFixture<KnowledgeSubjectComponent>;
  let component: KnowledgeSubjectComponent;
  let notes: {
    getSubject: jasmine.Spy;
    parseCodeBlocks: jasmine.Spy;
    executableCodeBlocks: jasmine.Spy;
    enrichSection: jasmine.Spy;
    updateSection: jasmine.Spy;
    updateChapter: jasmine.Spy;
    updateSubject: jasmine.Spy;
    createChapter: jasmine.Spy;
    createSection: jasmine.Spy;
    archiveSection: jasmine.Spy;
    restoreSection: jasmine.Spy;
    deleteSection: jasmine.Spy;
    deleteChapter: jasmine.Spy;
    deleteSubject: jasmine.Spy;
    search: jasmine.Spy;
    listDocuments: jasmine.Spy;
  };

  beforeEach(async () => {
    localStorage.clear();
    notes = {
      getSubject: jasmine.createSpy('getSubject').and.callFake(() => of(structuredClone(subject))),
      parseCodeBlocks: jasmine.createSpy('parseCodeBlocks').and.returnValue([]),
      executableCodeBlocks: jasmine.createSpy('executableCodeBlocks').and.returnValue([]),
      enrichSection: jasmine.createSpy('enrichSection').and.callFake((s: unknown) => s),
      updateSection: jasmine
        .createSpy('updateSection')
        .and.returnValue(of(structuredClone(subject.chapters[0].sections[0]))),
      updateChapter: jasmine
        .createSpy('updateChapter')
        .and.returnValue(of(structuredClone(subject.chapters[0]))),
      updateSubject: jasmine.createSpy('updateSubject').and.returnValue(of(structuredClone(subject))),
      createChapter: jasmine.createSpy('createChapter').and.returnValue(
        of({
          id: 'c3',
          subject_id: 'sub1',
          title: 'Untitled',
          order_index: 2,
          sections: [],
        })
      ),
      createSection: jasmine.createSpy('createSection').and.returnValue(
        of({
          id: 's2',
          chapter_id: 'c1',
          title: 'Untitled',
          content: '',
          order_index: 1,
          created_at: now,
          updated_at: now,
        })
      ),
      archiveSection: jasmine.createSpy('archiveSection').and.callFake((id: string) =>
        of({
          ...structuredClone(subject.chapters[0].sections[0]),
          id,
          archived_at: now,
        })
      ),
      restoreSection: jasmine.createSpy('restoreSection').and.callFake((id: string) =>
        of({
          id,
          chapter_id: 'c1',
          title: 'Test',
          content: 'hello',
          order_index: 0,
          created_at: now,
          updated_at: now,
          archived_at: null,
        })
      ),
      deleteSection: jasmine.createSpy('deleteSection').and.returnValue(of(void 0)),
      deleteChapter: jasmine.createSpy('deleteChapter').and.returnValue(of(void 0)),
      deleteSubject: jasmine.createSpy('deleteSubject').and.returnValue(of(void 0)),
      search: jasmine.createSpy('search').and.returnValue(of([])),
      listDocuments: jasmine.createSpy('listDocuments').and.returnValue(
        of([
          {
            chapter_id: 'c1',
            chapter_title: 'First',
            documents: [
              {
                id: 'pdf1',
                filename: 'notes.pdf',
                content_type: 'application/pdf',
                size_bytes: 1200,
                storage_backend: 'local',
                url: '/api/v1/files/pdf1/content',
                module: 'knowledge_notes',
                entity_id: 's1',
                created_at: now,
                section_id: 's1',
                section_title: 'Test',
                chapter_id: 'c1',
                chapter_title: 'First',
              },
            ],
          },
          {
            chapter_id: 'c2',
            chapter_title: 'Second',
            documents: [],
          },
        ])
      ),
    };

    await TestBed.configureTestingModule({
      imports: [KnowledgeSubjectComponent],
      providers: [
        provideHttpClient(),
        provideRouter([]),
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: { get: () => 'sub1' }, queryParamMap: { get: () => null } } },
        },
        { provide: KnowledgeNotesService, useValue: notes },
        {
          provide: ConfirmService,
          useValue: { confirm: () => Promise.resolve(true) },
        },
        {
          provide: FilesService,
          useValue: {
            list: (params?: { module?: string; entityId?: string }) =>
              of({
                items:
                  params?.module === 'knowledge_notes'
                    ? [
                        {
                          id: 'f1',
                          filename: 'shot.png',
                          content_type: 'image/png',
                          size_bytes: 12,
                          storage_backend: 'local',
                          url: '/api/v1/files/f1/content',
                          module: 'knowledge_notes',
                          entity_id: 's1',
                          created_at: now,
                        },
                      ]
                    : [],
                total: params?.module === 'knowledge_notes' ? 1 : 0,
              }),
            upload: () => of({}),
            delete: () => of(void 0),
            tokenUrl: () => of('blob:preview'),
            openInNewTab: () => undefined,
            saveAsDownload: () => undefined,
          },
        },
        {
          provide: BreakpointObserver,
          useValue: { observe: () => of({ breakpoints: {}, matches: true }) },
        },
        {
          provide: IntegrationsService,
          useValue: {
            getGitHub: () =>
              of({
                configured: false,
                enabled: false,
                connection_id: '',
                provider: 'github',
                status: 'not_configured',
                token_masked: null,
                repo: null,
                branch: 'main',
                base_path: '',
                notify_github_sync_in_app: false,
                notify_github_sync_telegram: false,
                last_sync_at: null,
              }),
            getGitHubSectionSyncStatuses: () => of({ sections: [] }),
          },
        },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(KnowledgeSubjectComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();
  });

  it('uses a breadcrumb and overflow menus instead of always-visible deletes', () => {
    const text = fixture.nativeElement.textContent as string;
    expect(text).toContain('Notes');
    expect(text).toContain('System Design');
    expect(text).toContain('Test');
    expect(text).toContain('Edit');
    expect(fixture.nativeElement.querySelector('[aria-label="Subject actions"]')).toBeTruthy();
    expect(fixture.nativeElement.querySelector('[aria-label="Section actions"]')).toBeTruthy();
    expect(fixture.nativeElement.querySelector('[aria-label="Chapter actions"]')).toBeTruthy();
    expect(fixture.nativeElement.querySelector('.btn-danger')).toBeFalsy();
  });

  it('opens existing sections in read mode by default', () => {
    expect(component.previewOnly()).toBeTrue();
    expect(fixture.nativeElement.querySelector('.kn-section-title-read')).toBeTruthy();
    expect(fixture.nativeElement.querySelector('.kn-section-title')).toBeFalsy();
  });

  it('opens newly created sections in edit mode', () => {
    (fixture.nativeElement.querySelector('[aria-label="New section"]') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(component.previewOnly()).toBeFalse();
    expect(fixture.nativeElement.querySelector('.kn-section-title')).toBeTruthy();
  });

  it('returns to read mode after saving existing content', () => {
    component.enterEditMode();
    fixture.detectChanges();
    component.form.controls.title.setValue('Changed title');
    component.save();
    fixture.detectChanges();
    expect(component.previewOnly()).toBeTrue();
  });

  it('stays in edit mode after auto-save while writing', () => {
    component.enterEditMode();
    fixture.detectChanges();
    component.form.controls.content.setValue('Draft in progress');
    (component as unknown as { saveIfDirty: (r: boolean) => void }).saveIfDirty(false);
    fixture.detectChanges();
    expect(component.previewOnly()).toBeFalse();
  });

  it('collapses and expands chapters from the chevron', () => {
    expect(component.isExpanded('c1')).toBeTrue();
    component.toggleChapter(component.subject()!.chapters[0], new Event('click'));
    fixture.detectChanges();
    expect(component.isExpanded('c1')).toBeFalse();
    expect(fixture.nativeElement.querySelector('.kn-section-list')).toBeFalsy();
    component.toggleChapter(component.subject()!.chapters[0], new Event('click'));
    fixture.detectChanges();
    expect(component.isExpanded('c1')).toBeTrue();
  });

  it('remembers the last visited section per chapter', () => {
    const chapter = component.subject()!.chapters[0];
    const extra: KnowledgeSection = {
      id: 's9',
      chapter_id: 'c1',
      title: 'Other',
      content: 'more',
      order_index: 1,
      created_at: now,
      updated_at: now,
    };
    chapter.sections.push(extra);
    component.selectSection(extra, chapter);
    component.toggleChapter(chapter, new Event('click'));
    component.toggleChapter(chapter, new Event('click'));
    expect(component.selected()?.id).toBe('s9');
  });

  it('opens the first incomplete section when reopening a subject', () => {
    localStorage.clear();
    const multi = structuredClone(subject);
    multi.chapters[0].sections[0].closed_at = now;
    multi.chapters.push({
      id: 'c3',
      subject_id: 'sub1',
      title: 'Third',
      order_index: 2,
      sections: [
        {
          id: 's3',
          chapter_id: 'c3',
          title: 'Todo',
          content: 'work',
          order_index: 0,
          created_at: now,
          updated_at: now,
        },
      ],
    });
    notes.getSubject.and.returnValue(of(multi));
    component.subject.set(multi);
    component.selected.set(null);
    (component as unknown as { restoreSelection: () => void }).restoreSelection();
    expect(component.selected()?.id).toBe('s3');
    expect(component.previewOnly()).toBeTrue();
  });

  it('opens first chapter first section when everything is completed', () => {
    localStorage.clear();
    const done = structuredClone(subject);
    done.chapters[0].sections[0].closed_at = now;
    done.chapters[0].closed_at = now;
    const resolved = resolveDefaultSection(done, 's1');
    expect(resolved?.section.id).toBe('s1');
    expect(isSectionComplete(done.chapters[0], done.chapters[0].sections[0])).toBeTrue();
  });

  it('prefers last edited incomplete section over earlier incomplete sections', () => {
    const multi = structuredClone(subject);
    multi.chapters.push({
      id: 'c3',
      subject_id: 'sub1',
      title: 'Third',
      order_index: 2,
      sections: [
        {
          id: 's3',
          chapter_id: 'c3',
          title: 'Later',
          content: 'work',
          order_index: 0,
          created_at: now,
          updated_at: now,
        },
      ],
    });
    const resolved = resolveDefaultSection(multi, 's3');
    expect(resolved?.section.id).toBe('s3');
  });

  it('marks a section completed and reopens it', () => {
    notes.updateSection.and.returnValue(
      of({ ...structuredClone(subject.chapters[0].sections[0]), closed_at: now, revision: 2 })
    );
    component.toggleSectionClosed(component.subject()!.chapters[0].sections[0], true);
    expect(notes.updateSection).toHaveBeenCalledWith('s1', { closed: true, base_revision: 1 });
    notes.updateSection.and.returnValue(
      of({ ...structuredClone(subject.chapters[0].sections[0]), closed_at: null })
    );
    component.toggleSectionClosed(component.subject()!.chapters[0].sections[0], false);
    expect(notes.updateSection).toHaveBeenCalledWith('s1', { closed: false, base_revision: 2 });
  });

  it('opens subject rename, edit details, and delete from the overflow menu', () => {
    (fixture.nativeElement.querySelector('[aria-label="Subject actions"]') as HTMLButtonElement).click();
    fixture.detectChanges();
    const items = Array.from(fixture.nativeElement.querySelectorAll('.menu-item')) as HTMLButtonElement[];
    expect(items.map((el) => el.textContent?.trim())).toEqual(['Rename', 'Edit details', 'Documents', 'Delete']);
  });

  it('keeps chapter rename/delete behind the chapter overflow', () => {
    component.toggleMenu('chapter:c1', new Event('click'));
    fixture.detectChanges();
    const items = Array.from(fixture.nativeElement.querySelectorAll('.menu-item')) as HTMLButtonElement[];
    expect(items.map((el) => el.textContent?.trim())).toEqual([
      'Rename',
      'Mark chapter completed',
      'Documents',
      'Delete',
    ]);
  });

  it('adds a chapter from the plus control and enters inline rename', () => {
    (fixture.nativeElement.querySelector('[aria-label="New chapter"]') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(notes.createChapter).toHaveBeenCalledWith('sub1', { title: 'Untitled' });
    expect(component.renaming()).toEqual({ kind: 'chapter', id: 'c3' });
    expect(fixture.nativeElement.querySelector('[aria-label="Rename chapter"]')).toBeTruthy();
  });

  it('adds a section from the chapter plus control', () => {
    (fixture.nativeElement.querySelector('[aria-label="New section"]') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(notes.createSection).toHaveBeenCalledWith('c1', { title: 'Untitled', content: '' });
    expect(component.selected()?.id).toBe('s2');
    expect(component.selected()?.content).toBe('');
    expect(component.form.controls.content.value).toBe('');
    expect(component.renaming()).toEqual({ kind: 'section', id: 's2' });
    expect(fixture.nativeElement.querySelector('[aria-label="Rename section"]')).toBeTruthy();
  });

  it('focuses the inline rename field after adding a section', async () => {
    (fixture.nativeElement.querySelector('[aria-label="New section"]') as HTMLButtonElement).click();
    fixture.detectChanges();
    await fixture.whenStable();
    await new Promise((resolve) => setTimeout(resolve, 100));
    fixture.detectChanges();
    const input = fixture.nativeElement.querySelector('[aria-label="Rename section"]') as HTMLInputElement;
    expect(input).toBeTruthy();
    expect(document.activeElement).toBe(input);
  });

  it('numbers chapters and updates after reorder', () => {
    const chapters = Array.from(fixture.nativeElement.querySelectorAll('.kn-index--chapter')) as HTMLElement[];
    expect(chapters.map((el) => el.textContent?.trim())).toEqual(['1', '2']);
    expect(fixture.nativeElement.querySelector('.kn-index--section')).toBeFalsy();
    component.onChapterDrop({
      previousIndex: 0,
      currentIndex: 1,
      container: { data: component.subject()!.chapters, id: 'chapters' },
      previousContainer: { data: component.subject()!.chapters, id: 'chapters' },
    } as CdkDragDrop<KnowledgeChapter[]>);
    fixture.detectChanges();
    const reordered = Array.from(fixture.nativeElement.querySelectorAll('.kn-chapter__title')) as HTMLElement[];
    expect(reordered.map((el) => el.textContent?.trim())).toEqual(['Second', 'First']);
    expect(
      Array.from(
        fixture.nativeElement.querySelectorAll('.kn-index--chapter') as NodeListOf<HTMLElement>
      ).map((el) => el.textContent?.trim())
    ).toEqual(['1', '2']);
  });

  it('deletes a section from the hover bin by archiving it', async () => {
    expect(fixture.nativeElement.querySelector('[aria-label="Section list actions"]')).toBeFalsy();
    const bin = fixture.nativeElement.querySelector('[aria-label="Delete section"]') as HTMLButtonElement;
    expect(bin).toBeTruthy();
    bin.click();
    await fixture.whenStable();
    fixture.detectChanges();
    expect(notes.archiveSection).toHaveBeenCalledWith('s1');
    expect(notes.deleteSection).not.toHaveBeenCalled();
    expect(component.subject()!.chapters[0].sections.find((s) => s.id === 's1')).toBeUndefined();
    expect(component.archivedSections().some((s) => s.id === 's1')).toBeTrue();
    expect(fixture.nativeElement.textContent).toContain('Archived');
  });

  it('permanently deletes from the archived panel', async () => {
    await component.deleteSection(component.subject()!.chapters[0].sections[0]);
    fixture.detectChanges();
    notes.deleteSection.calls.reset();
    const archived = component.archivedSections()[0];
    await component.deletePermanently(archived);
    expect(notes.deleteSection).toHaveBeenCalledWith('s1');
  });

  it('renames a chapter on double-click commit', () => {
    const title = fixture.nativeElement.querySelector('.kn-chapter__title') as HTMLElement;
    title.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
    fixture.detectChanges();
    const input = fixture.nativeElement.querySelector('[aria-label="Rename chapter"]') as HTMLInputElement;
    expect(input).toBeTruthy();
    input.value = 'Renamed';
    input.dispatchEvent(new Event('blur'));
    fixture.detectChanges();
    expect(notes.updateChapter).toHaveBeenCalledWith('c1', { title: 'Renamed' });
  });

  it('persists chapter reorder', () => {
    const chapters = component.subject()!.chapters;
    component.onChapterDrop({
      previousIndex: 0,
      currentIndex: 1,
      container: { data: chapters, id: 'chapters' },
      previousContainer: { data: chapters, id: 'chapters' },
    } as CdkDragDrop<KnowledgeChapter[]>);
    expect(component.subject()!.chapters.map((c) => c.id)).toEqual(['c2', 'c1']);
    expect(notes.updateChapter).toHaveBeenCalledWith('c2', { order_index: 0 });
    expect(notes.updateChapter).toHaveBeenCalledWith('c1', { order_index: 1 });
  });

  it('persists section reorder within a chapter', () => {
    const extra: KnowledgeSection = {
      id: 's9',
      chapter_id: 'c1',
      title: 'Other',
      content: '',
      order_index: 1,
      created_at: now,
      updated_at: now,
    };
    const list = component.subject()!.chapters[0].sections;
    list.push(extra);
    component.onSectionDrop({
      previousIndex: 0,
      currentIndex: 1,
      container: { data: list, id: 'kn-sec-c1' },
      previousContainer: { data: list, id: 'kn-sec-c1' },
    } as CdkDragDrop<KnowledgeSection[]>);
    expect(list.map((s) => s.id)).toEqual(['s9', 's1']);
    expect(notes.updateSection).toHaveBeenCalledWith('s9', { order_index: 0, chapter_id: 'c1' });
    expect(notes.updateSection).toHaveBeenCalledWith('s1', { order_index: 1, chapter_id: 'c1' });
  });

  it('shows a quiet sync state and skips Save when already synced', () => {
    component.enterEditMode();
    fixture.detectChanges();
    expect(component.syncState()).toBe('synced');
    expect(fixture.nativeElement.textContent).toContain('Synced');
    const save = Array.from(fixture.nativeElement.querySelectorAll('button') as HTMLButtonElement[]).find(
      (el) => el.textContent?.trim() === 'Save'
    );
    expect(save?.disabled).toBeTrue();
    notes.updateSection.calls.reset();
    component.save();
    expect(notes.updateSection).not.toHaveBeenCalled();
  });

  it('saves only after the document is dirty', () => {
    component.enterEditMode();
    fixture.detectChanges();
    notes.updateSection.calls.reset();
    component.form.controls.title.setValue('Changed title');
    fixture.detectChanges();
    expect(component.syncState()).toBe('unsaved');
    expect(fixture.nativeElement.textContent).toContain('Unsaved');
    component.save();
    expect(notes.updateSection).toHaveBeenCalledWith('s1', {
      title: 'Changed title',
      content: 'hello',
      base_revision: 1,
    });
    expect(component.syncState()).toBe('synced');
    expect(component.previewOnly()).toBeTrue();
  });

  it('resizes the sidebar and clamps width', () => {
    component.sidebarWidth.set(256);
    component.onResizeKeydown(new KeyboardEvent('keydown', { key: 'ArrowRight' }));
    expect(component.sidebarWidth()).toBe(272);
    component.sidebarWidth.set(180);
    component.onResizeKeydown(new KeyboardEvent('keydown', { key: 'ArrowLeft' }));
    expect(component.sidebarWidth()).toBe(180);
    component.resetSidebarWidth();
    expect(component.sidebarWidth()).toBe(256);
  });

  it('shows document history and additional documents for the selected section', () => {
    const text = fixture.nativeElement.textContent as string;
    expect(text).toContain('Document history');
    expect(text).toContain('Additional documents');
    expect(text).toContain('Preview');
    expect(text).toContain('shot.png');
  });

  it('removes file markdown from the note when a document is deleted', () => {
    notes.updateSection.calls.reset();
    const id = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee';
    component.form.controls.content.setValue(`See ![shot.png](/api/v1/files/${id}/content)\nmore`);
    component.onDocumentRemoved({
      id,
      filename: 'shot.png',
      content_type: 'image/png',
      size_bytes: 12,
      storage_backend: 'local',
      url: `/api/v1/files/${id}/content`,
      module: 'knowledge_notes',
      entity_id: 's1',
      created_at: now,
    });
    expect(component.form.controls.content.value).toBe('See\nmore');
    expect(notes.updateSection).toHaveBeenCalledWith('s1', {
      title: 'Test',
      content: 'See\nmore',
      base_revision: 1,
    });
  });

  it('strips image and link markdown for a file id', () => {
    const id = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee';
    const md = `Intro\n\n![shot.png](/api/v1/files/${id}/content)\n\n[notes.pdf](/api/v1/files/${id}/content)\n\nEnd`;
    expect(stripFileMarkdown(md, id)).toBe('Intro\n\nEnd');
  });

  it('opens chapter documents grouped by chapter', () => {
    component.openDocuments();
    fixture.detectChanges();
    expect(notes.listDocuments).toHaveBeenCalledWith('sub1', null);
    expect(component.documentsOpen()).toBeTrue();
    const text = fixture.nativeElement.textContent as string;
    expect(text).toContain('Documents');
    expect(text).toContain('notes.pdf');
    expect(text).toContain('No PDF or Word documents in this chapter.');
    expect(fixture.nativeElement.querySelector('[data-testid="kn-chapter-documents"]')).toBeTruthy();
  });

  it('filters documents to one chapter from the chapter menu', () => {
    component.openDocuments('c2');
    fixture.detectChanges();
    expect(notes.listDocuments).toHaveBeenCalledWith('sub1', 'c2');
    expect(component.documentsChapterId()).toBe('c2');
  });

  it('returns to the note from the documents view', () => {
    component.openDocuments();
    fixture.detectChanges();
    component.closeDocuments();
    fixture.detectChanges();
    expect(component.documentsOpen()).toBeFalse();
    expect(fixture.nativeElement.querySelector('[data-testid="kn-chapter-documents"]')).toBeFalsy();
    expect(fixture.nativeElement.textContent).toContain('Document history');
  });

  it('strips markdown for an inline document deleted from another section', () => {
    notes.updateSection.calls.reset();
    notes.listDocuments.calls.reset();
    component.openDocuments();
    const extra: KnowledgeSection = {
      id: 's9',
      chapter_id: 'c1',
      title: 'Other',
      content: 'See [notes.pdf](/api/v1/files/pdf1/content)',
      revision: 3,
      order_index: 1,
      created_at: now,
      updated_at: now,
    };
    component.subject()!.chapters[0].sections.push(extra);
    component.onChapterDocumentRemoved({
      id: 'pdf1',
      filename: 'notes.pdf',
      content_type: 'application/pdf',
      size_bytes: 1200,
      storage_backend: 'local',
      url: '/api/v1/files/pdf1/content',
      module: 'knowledge_notes',
      entity_id: 's9',
      created_at: now,
      section_id: 's9',
      section_title: 'Other',
      chapter_id: 'c1',
      chapter_title: 'First',
    });
    expect(notes.updateSection).toHaveBeenCalledWith('s9', {
      title: 'Other',
      content: 'See',
      base_revision: 3,
    });
    expect(notes.listDocuments).toHaveBeenCalled();
  });
});
