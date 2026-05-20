import MonacoEditor from "@monaco-editor/react";
import type { Language } from "../types";

interface Props {
  language: Language;
  value: string;
  onChange: (v: string) => void;
}

const MONACO_LANG: Record<Language, string> = {
  python: "python",
  node: "javascript",
  cpp: "cpp",
};

export function Editor({ language, value, onChange }: Props) {
  return (
    <MonacoEditor
      height="100%"
      theme="vs-dark"
      language={MONACO_LANG[language]}
      value={value}
      onChange={(v) => onChange(v ?? "")}
      options={{
        minimap: { enabled: false },
        fontSize: 13,
        scrollBeyondLastLine: false,
        wordWrap: "on",
        renderLineHighlight: "all",
        tabSize: 4,
      }}
    />
  );
}
