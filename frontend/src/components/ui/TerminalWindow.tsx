"use client";

import { useState, useEffect, type ReactNode } from "react";

import { cn } from "@/lib/utils";

interface TerminalWindowProps {
  title?: string;
  children: ReactNode;
  className?: string;
  showHeader?: boolean;
}

export function TerminalWindow({
  title = "terminal",
  children,
  className,
  showHeader = true,
}: TerminalWindowProps) {
  return (
    <div className={cn("terminal-window", className)}>
      {showHeader && (
        <div className="terminal-header">
          <div className="flex gap-1.5">
            <div className="terminal-dot terminal-dot-red" />
            <div className="terminal-dot terminal-dot-yellow" />
            <div className="terminal-dot terminal-dot-green" />
          </div>
          <span className="ml-2 font-mono text-xs text-neutral-500">{title}</span>
        </div>
      )}
      <div className="terminal-body">{children}</div>
    </div>
  );
}

interface TerminalLineProps {
  prompt?: string;
  command?: string;
  output?: string;
  isTyping?: boolean;
  typingSpeed?: number;
  showCursor?: boolean;
  onComplete?: () => void;
}

export function TerminalLine({
  prompt = "$",
  command = "",
  output,
  isTyping = false,
  typingSpeed = 50,
  showCursor = false,
  onComplete,
}: TerminalLineProps) {
  const [displayedCommand, setDisplayedCommand] = useState(isTyping ? "" : command);
  const [showOutput, setShowOutput] = useState(!isTyping);

  useEffect(() => {
    if (!isTyping) {
      setDisplayedCommand(command);
      setShowOutput(true);
      return;
    }

    let currentIndex = 0;
    setDisplayedCommand("");
    setShowOutput(false);

    const typeInterval = setInterval(() => {
      if (currentIndex < command.length) {
        setDisplayedCommand(command.slice(0, currentIndex + 1));
        currentIndex++;
      } else {
        clearInterval(typeInterval);
        setTimeout(() => {
          setShowOutput(true);
          onComplete?.();
        }, 300);
      }
    }, typingSpeed);

    return () => clearInterval(typeInterval);
  }, [command, isTyping, typingSpeed, onComplete]);

  return (
    <div className="space-y-1">
      <div className="flex items-center gap-2">
        <span className="terminal-prompt">{prompt}</span>
        <span className="text-neutral-100">{displayedCommand}</span>
        {showCursor && !showOutput && <span className="terminal-cursor" />}
      </div>
      {showOutput && output && (
        <div className="whitespace-pre-wrap pl-4 text-neutral-400">{output}</div>
      )}
    </div>
  );
}

interface AnimatedTerminalProps {
  lines: Array<{
    prompt?: string;
    command: string;
    output?: string;
    delay?: number;
  }>;
  className?: string;
  loop?: boolean;
  onComplete?: () => void;
}

export function AnimatedTerminal({
  lines,
  className,
  loop = true,
  onComplete,
}: AnimatedTerminalProps) {
  const [currentLineIndex, setCurrentLineIndex] = useState(0);
  const [completedLines, setCompletedLines] = useState<number[]>([]);

  useEffect(() => {
    if (currentLineIndex >= lines.length) {
      onComplete?.();
      if (loop) {
        const resetTimer = setTimeout(() => {
          setCurrentLineIndex(0);
          setCompletedLines([]);
        }, 3000);
        return () => clearTimeout(resetTimer);
      }
      return;
    }

    const currentLine = lines[currentLineIndex];
    const delay = currentLine.delay || 500;

    const timer = setTimeout(
      () => {
        setCompletedLines((prev) => [...prev, currentLineIndex]);
        setCurrentLineIndex((prev) => prev + 1);
      },
      delay + currentLine.command.length * 50 + 500
    );

    return () => clearTimeout(timer);
  }, [currentLineIndex, lines, loop, onComplete]);

  return (
    <TerminalWindow title="fullrestore" className={className}>
      <div className="space-y-2">
        {lines.map((line, index) => {
          if (index > currentLineIndex) return null;

          const isCurrentLine = index === currentLineIndex;
          const isCompleted = completedLines.includes(index);

          return (
            <TerminalLine
              key={index}
              prompt={line.prompt}
              command={line.command}
              output={isCompleted || !isCurrentLine ? line.output : undefined}
              isTyping={isCurrentLine && !isCompleted}
              showCursor={isCurrentLine && !isCompleted}
            />
          );
        })}
      </div>
    </TerminalWindow>
  );
}
