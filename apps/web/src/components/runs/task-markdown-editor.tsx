import { useMemo, useRef, useState, type ReactNode } from "react";
import {
  Bold,
  Code2,
  Eye,
  FileUp,
  Heading1,
  Heading2,
  Italic,
  Link2,
  List,
  ListOrdered,
  PencilLine,
  Quote,
  Underline,
  X,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeRaw from "rehype-raw";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import { cn } from "@/lib/utils";

interface TaskMarkdownEditorProps {
  value: string;
  onChange: (value: string) => void;
  label: string;
  placeholder: string;
  helperText?: string;
  workspace?: boolean;
  inputFiles: File[];
  onInputFilesChange: (files: File[]) => void;
  inputFilesLabel: string;
  inputFilesHelp: string;
  emptyPreviewLabel: string;
  draftStatusLabel?: string;
  headerActions?: ReactNode;
}

type EditorAction = {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  title: string;
  run: () => void;
};

type ViewMode = "edit" | "preview";

type EditorSnapshot = {
  value: string;
  selectionStart: number;
  selectionEnd: number;
};

export function TaskMarkdownEditor({
  value,
  onChange,
  label,
  placeholder,
  helperText,
  workspace = false,
  inputFiles,
  onInputFilesChange,
  inputFilesLabel,
  inputFilesHelp,
  emptyPreviewLabel,
  draftStatusLabel,
  headerActions,
}: TaskMarkdownEditorProps) {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const folderInputRef = useRef<HTMLInputElement | null>(null);
  const undoStackRef = useRef<EditorSnapshot[]>([]);
  const redoStackRef = useRef<EditorSnapshot[]>([]);
  const [viewMode, setViewMode] = useState<ViewMode>("edit");
  const [isDraggingFiles, setIsDraggingFiles] = useState(false);

  function getFileRelativePath(file: File) {
    const relativePath = (file as File & { webkitRelativePath?: string }).webkitRelativePath;
    return relativePath && relativePath.trim() ? relativePath.trim() : file.name;
  }

  function mergeFiles(nextFiles: File[]) {
    const merged = new Map<string, File>();
    for (const file of [...inputFiles, ...nextFiles]) {
      const relativePath = getFileRelativePath(file);
      merged.set(`${relativePath}:${file.size}:${file.lastModified}`, file);
    }
    onInputFilesChange(Array.from(merged.values()));
  }

  function removeFile(target: File) {
    const targetKey = `${getFileRelativePath(target)}:${target.size}:${target.lastModified}`;
    onInputFilesChange(
      inputFiles.filter(
        (file) => `${getFileRelativePath(file)}:${file.size}:${file.lastModified}` !== targetKey,
      ),
    );
  }

  function getSelectionSnapshot(): EditorSnapshot {
    return {
      value,
      selectionStart: textareaRef.current?.selectionStart ?? value.length,
      selectionEnd: textareaRef.current?.selectionEnd ?? value.length,
    };
  }

  function restoreSnapshot(snapshot: EditorSnapshot) {
    onChange(snapshot.value);
    requestAnimationFrame(() => {
      if (!textareaRef.current) {
        return;
      }
      textareaRef.current.focus();
      textareaRef.current.setSelectionRange(snapshot.selectionStart, snapshot.selectionEnd);
    });
  }

  function pushUndoSnapshot() {
    undoStackRef.current.push(getSelectionSnapshot());
    if (undoStackRef.current.length > 100) {
      undoStackRef.current.shift();
    }
    redoStackRef.current = [];
  }

  function updateValue(nextValue: string, selectionStart?: number, selectionEnd?: number) {
    onChange(nextValue);
    requestAnimationFrame(() => {
      if (!textareaRef.current) {
        return;
      }
      textareaRef.current.focus();
      if (selectionStart !== undefined && selectionEnd !== undefined) {
        textareaRef.current.setSelectionRange(selectionStart, selectionEnd);
      }
    });
  }

  function withSelection(
    transform: (selected: string, start: number, end: number, current: string) => {
      value: string;
      selectionStart?: number;
      selectionEnd?: number;
    },
    options?: { trackUndo?: boolean },
  ) {
    const textarea = textareaRef.current;
    const start = textarea?.selectionStart ?? value.length;
    const end = textarea?.selectionEnd ?? value.length;
    const selected = value.slice(start, end);
    if (options?.trackUndo ?? true) {
      pushUndoSnapshot();
    }
    const result = transform(selected, start, end, value);
    updateValue(result.value, result.selectionStart, result.selectionEnd);
  }

  function wrapSelection(before: string, after = before, fallback = "текст") {
    withSelection((selected, start, end, current) => {
      const content = selected || fallback;
      const next = `${current.slice(0, start)}${before}${content}${after}${current.slice(end)}`;
      return {
        value: next,
        selectionStart: start + before.length,
        selectionEnd: start + before.length + content.length,
      };
    });
  }

  function applyBlock(content: string, start: number, end: number, current: string) {
    const before = current.slice(0, start);
    const after = current.slice(end);
    const needsLeadingBreak = before.length > 0 && !before.endsWith("\n\n");
    const needsTrailingBreak = after.length > 0 && !after.startsWith("\n\n");
    const leading = before.length === 0 ? "" : before.endsWith("\n\n") ? "" : before.endsWith("\n") ? "\n" : "\n\n";
    const trailing = after.length === 0 ? "" : after.startsWith("\n\n") ? "" : after.startsWith("\n") ? "\n" : "\n\n";
    const next = `${before}${needsLeadingBreak ? leading : ""}${content}${needsTrailingBreak ? trailing : ""}${after}`;
    const selectionStart = before.length + (needsLeadingBreak ? leading.length : 0);
    return {
      value: next,
      selectionStart,
      selectionEnd: selectionStart + content.length,
    };
  }

  function prefixLines(prefix: string, fallback = "элемент") {
    withSelection((selected, start, end, current) => {
      const content = (selected || fallback)
        .split("\n")
        .map((line) => `${prefix}${line}`)
        .join("\n");
      return applyBlock(content, start, end, current);
    });
  }

  function prefixOrderedLines(fallback = "пункт списка") {
    withSelection((selected, start, end, current) => {
      const content = (selected || fallback)
        .split("\n")
        .map((line, index) => `${index + 1}. ${line}`)
        .join("\n");
      return applyBlock(content, start, end, current);
    });
  }

  function wrapCodeBlock() {
    withSelection((selected, start, end, current) => {
      const content = selected || "код";
      const wrapped = `\`\`\`\n${content}\n\`\`\``;
      const result = applyBlock(wrapped, start, end, current);
      return {
        value: result.value,
        selectionStart: result.selectionStart + 4,
        selectionEnd: result.selectionStart + 4 + content.length,
      };
    });
  }

  function applyAction(action: () => void) {
    action();
  }

  function undo() {
    if (undoStackRef.current.length === 0) {
      return false;
    }
    const previous = undoStackRef.current.pop();
    if (!previous) {
      return false;
    }
    redoStackRef.current.push(getSelectionSnapshot());
    restoreSnapshot(previous);
    return true;
  }

  function redo() {
    if (redoStackRef.current.length === 0) {
      return false;
    }
    const next = redoStackRef.current.pop();
    if (!next) {
      return false;
    }
    undoStackRef.current.push(getSelectionSnapshot());
    restoreSnapshot(next);
    return true;
  }

  function handleKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    const modifierPressed = event.metaKey || event.ctrlKey;
    if (!modifierPressed) {
      return;
    }

    const key = event.key.toLowerCase();

    if (key === "z") {
      if (!event.shiftKey) {
        if (undo()) {
          event.preventDefault();
        }
        return;
      }
      if (redo()) {
        event.preventDefault();
      }
      return;
    }

    if (key === "b") {
      event.preventDefault();
      applyAction(() => wrapSelection("**", "**", "важный текст"));
      return;
    }
    if (key === "i") {
      event.preventDefault();
      applyAction(() => wrapSelection("*", "*", "акцент"));
      return;
    }
    if (key === "u") {
      event.preventDefault();
      applyAction(() => wrapSelection("<u>", "</u>", "подчёркнутый текст"));
      return;
    }
    if (event.shiftKey && key === "8") {
      event.preventDefault();
      applyAction(() => prefixLines("- ", "пункт списка"));
      return;
    }
    if (event.shiftKey && key === "7") {
      event.preventDefault();
      applyAction(() => prefixOrderedLines("пункт списка"));
      return;
    }
    if (event.shiftKey && key === "k") {
      event.preventDefault();
      applyAction(wrapCodeBlock);
      return;
    }
    if (event.altKey && key === "1") {
      event.preventDefault();
      applyAction(() => prefixLines("# ", "Заголовок"));
      return;
    }
    if (event.altKey && key === "2") {
      event.preventDefault();
      applyAction(() => prefixLines("## ", "Подзаголовок"));
    }
  }

  const actions = useMemo<EditorAction[]>(
    () => [
      { icon: Heading1, label: "Заголовок", title: "Заголовок (Ctrl/Cmd+Alt+1)", run: () => prefixLines("# ", "Заголовок") },
      { icon: Heading2, label: "Подзаг.", title: "Подзаголовок (Ctrl/Cmd+Alt+2)", run: () => prefixLines("## ", "Подзаголовок") },
      { icon: Bold, label: "Жирный", title: "Жирный (Ctrl/Cmd+B)", run: () => wrapSelection("**", "**", "важный текст") },
      { icon: Italic, label: "Курсив", title: "Курсив (Ctrl/Cmd+I)", run: () => wrapSelection("*", "*", "акцент") },
      { icon: Underline, label: "Подчерк.", title: "Подчеркнуть (Ctrl/Cmd+U)", run: () => wrapSelection("<u>", "</u>", "подчёркнутый текст") },
      { icon: List, label: "Список", title: "Маркированный список (Ctrl/Cmd+Shift+8)", run: () => prefixLines("- ", "пункт списка") },
      { icon: ListOrdered, label: "Нум.", title: "Нумерованный список (Ctrl/Cmd+Shift+7)", run: () => prefixOrderedLines("пункт списка") },
      { icon: Quote, label: "Цитата", title: "Цитата", run: () => prefixLines("> ", "цитата") },
      { icon: Code2, label: "Код", title: "Код-блок (Ctrl/Cmd+Shift+K)", run: wrapCodeBlock },
      { icon: Link2, label: "Ссылка", title: "Ссылка", run: () => wrapSelection("[", "](https://example.com)", "описание") },
    ],
    [value],
  );

  const hasContent = value.trim().length > 0;

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <label htmlFor="task-markdown-editor" className="block text-sm font-medium mb-1.5">
            {label}
          </label>
          {helperText && <p className="text-xs text-muted-foreground">{helperText}</p>}
        </div>
        <div className="flex items-center gap-2">
          {headerActions}
          {draftStatusLabel && <p className="whitespace-nowrap text-xs text-muted-foreground">{draftStatusLabel}</p>}
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-border bg-card">
        <div className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-2 border-b border-border bg-background/95 px-3 py-2 backdrop-blur supports-[backdrop-filter]:bg-background/75">
          <div className="flex flex-wrap items-center gap-1">
            {actions.map((action) => {
              const Icon = action.icon;
              return (
                <button
                  key={action.label}
                  type="button"
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => applyAction(action.run)}
                  className="inline-flex items-center gap-1 rounded-md border border-transparent px-2.5 py-1.5 text-xs text-muted-foreground transition-colors hover:border-border hover:bg-muted hover:text-foreground"
                  title={action.title}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{action.label}</span>
                </button>
              );
            })}
          </div>

          <div className="inline-flex rounded-lg border border-border bg-background p-1">
            <button
              type="button"
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => setViewMode("edit")}
              className={cn(
                "inline-flex items-center gap-1 rounded-md px-3 py-1.5 text-xs transition-colors",
                viewMode === "edit" ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              <PencilLine className="h-3.5 w-3.5" />
              <span>Редактор</span>
            </button>
            <button
              type="button"
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => setViewMode("preview")}
              className={cn(
                "inline-flex items-center gap-1 rounded-md px-3 py-1.5 text-xs transition-colors",
                viewMode === "preview" ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              <Eye className="h-3.5 w-3.5" />
              <span>Превью</span>
            </button>
          </div>
        </div>

        <div className="bg-card">
          {viewMode === "edit" ? (
            <div
              className={cn("relative", isDraggingFiles && "bg-primary/5")}
              onDragOver={(event) => {
                event.preventDefault();
                if (event.dataTransfer.types.includes("Files")) {
                  setIsDraggingFiles(true);
                }
              }}
              onDragLeave={(event) => {
                if (event.currentTarget.contains(event.relatedTarget as Node | null)) {
                  return;
                }
                setIsDraggingFiles(false);
              }}
              onDrop={(event) => {
                event.preventDefault();
                setIsDraggingFiles(false);
                const files = Array.from(event.dataTransfer.files ?? []);
                if (files.length > 0) {
                  mergeFiles(files);
                }
              }}
            >
              <textarea
                id="task-markdown-editor"
                ref={textareaRef}
                value={value}
                onChange={(event) => onChange(event.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={placeholder}
                className={cn(
                  "scrollbar-hidden w-full resize-none overflow-y-auto bg-card px-4 py-4 text-sm leading-6 placeholder:text-muted-foreground focus:outline-none",
                  workspace ? "min-h-[560px] lg:min-h-[760px]" : "min-h-[360px]",
                )}
              />
              {isDraggingFiles && (
                <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-background/85 text-sm text-muted-foreground">
                  Перетащите файлы, чтобы приложить их к задаче.
                </div>
              )}
            </div>
          ) : (
            <div
              className={cn(
                "markdown-preview scrollbar-hidden overflow-y-auto px-4 py-4 text-sm",
                workspace ? "min-h-[560px] lg:min-h-[760px]" : "min-h-[360px]",
              )}
            >
              {hasContent ? (
                <ReactMarkdown remarkPlugins={[remarkGfm, remarkBreaks]} rehypePlugins={[rehypeRaw]}>
                  {value}
                </ReactMarkdown>
              ) : (
                <p className="text-muted-foreground">{emptyPreviewLabel}</p>
              )}
            </div>
          )}
        </div>

        <div className="space-y-3 border-t border-border px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-medium">{inputFilesLabel}</p>
              <p className="text-xs text-muted-foreground">{inputFilesHelp}</p>
            </div>
            <div className="flex items-center gap-2">
              <input
                ref={fileInputRef}
                type="file"
                multiple
                className="hidden"
                onChange={(event) => {
                  const files = Array.from(event.target.files ?? []);
                  if (files.length > 0) {
                    mergeFiles(files);
                    event.target.value = "";
                  }
                }}
              />
              <input
                ref={folderInputRef}
                type="file"
                multiple
                className="hidden"
                {...({ webkitdirectory: "", directory: "" } as Record<string, string>)}
                onChange={(event) => {
                  const files = Array.from(event.target.files ?? []);
                  if (files.length > 0) {
                    mergeFiles(files);
                    event.target.value = "";
                  }
                }}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              >
                <FileUp className="h-4 w-4" />
                <span>Добавить файлы</span>
              </button>
              <button
                type="button"
                onClick={() => folderInputRef.current?.click()}
                className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              >
                <FileUp className="h-4 w-4" />
                <span>Добавить папку</span>
              </button>
            </div>
          </div>

          {inputFiles.length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {inputFiles.map((file) => {
                const relativePath = getFileRelativePath(file);
                const key = `${relativePath}:${file.size}:${file.lastModified}`;
                return (
                  <span
                    key={key}
                    className="inline-flex items-center gap-2 rounded-full border border-border bg-background px-3 py-1.5 text-xs text-muted-foreground"
                  >
                    <span>{relativePath}</span>
                    <button
                      type="button"
                      onClick={() => removeFile(file)}
                      className="text-muted-foreground transition-colors hover:text-foreground"
                      title="Удалить файл"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </span>
                );
              })}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-border px-3 py-3 text-sm text-muted-foreground">
              Перетащите файлы в редактор или выберите файлы/папку кнопками выше.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
