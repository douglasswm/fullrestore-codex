"use client";

import { HelpCircle, Loader2, Send } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";

export interface AgentQuestion {
  question_id: string;
  question: string;
  options?: string[];
  allow_freeform: boolean;
  context?: string;
}

interface QuestionCardProps {
  question: AgentQuestion;
  onAnswer: (questionId: string, answer: string) => Promise<void>;
  isSubmitting?: boolean;
}

export function QuestionCard({ question, onAnswer, isSubmitting = false }: QuestionCardProps) {
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [freeformText, setFreeformText] = useState("");
  const [showFreeform, setShowFreeform] = useState(
    !question.options || question.options.length === 0
  );

  const handleSubmit = async () => {
    const answer = showFreeform ? freeformText : selectedOption;
    if (!answer) return;
    await onAnswer(question.question_id, answer);
  };

  const canSubmit =
    (showFreeform && freeformText.trim().length > 0) || (!showFreeform && selectedOption !== null);

  return (
    <div className="my-3 overflow-hidden border border-blue-200 bg-blue-50 dark:border-blue-800 dark:bg-blue-900/20">
      {/* Header */}
      <div className="flex items-center gap-2 border-b border-blue-200 bg-blue-100 p-3 dark:border-blue-800 dark:bg-blue-900/30">
        <HelpCircle className="h-5 w-5 text-blue-600 dark:text-blue-400" />
        <span className="font-semibold text-gray-900 dark:text-gray-100">
          Agent needs clarification
        </span>
      </div>

      {/* Content */}
      <div className="p-4">
        {/* Context */}
        {question.context && (
          <p className="mb-3 text-sm text-gray-600 dark:text-gray-400">{question.context}</p>
        )}

        {/* Question */}
        <p className="mb-4 text-gray-900 dark:text-gray-100">{question.question}</p>

        {/* Options */}
        {question.options && question.options.length > 0 && !showFreeform && (
          <div className="mb-4 space-y-2">
            {question.options.map((option, index) => (
              <button
                key={index}
                onClick={() => setSelectedOption(option)}
                disabled={isSubmitting}
                className={cn(
                  "w-full rounded-md border p-3 text-left transition-colors",
                  selectedOption === option
                    ? "border-blue-500 bg-blue-100 dark:bg-blue-900/50"
                    : "border-gray-200 bg-white hover:border-blue-300 dark:border-gray-700 dark:bg-gray-800 dark:hover:border-blue-600"
                )}
              >
                <span className="text-sm text-gray-900 dark:text-gray-100">{option}</span>
              </button>
            ))}

            {question.allow_freeform && (
              <button
                onClick={() => setShowFreeform(true)}
                className="mt-2 text-sm text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
              >
                Enter custom answer instead...
              </button>
            )}
          </div>
        )}

        {/* Freeform input */}
        {showFreeform && (
          <div className="mb-4">
            <textarea
              value={freeformText}
              onChange={(e) => setFreeformText(e.target.value)}
              disabled={isSubmitting}
              placeholder="Type your answer..."
              className="w-full rounded-md border border-gray-300 p-3 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"
              rows={3}
            />
            {question.options && question.options.length > 0 && (
              <button
                onClick={() => {
                  setShowFreeform(false);
                  setFreeformText("");
                }}
                className="mt-2 text-sm text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
              >
                Choose from options instead...
              </button>
            )}
          </div>
        )}

        {/* Submit button */}
        <Button
          onClick={handleSubmit}
          disabled={!canSubmit || isSubmitting}
          className="w-full bg-blue-600 text-white hover:bg-blue-700"
        >
          {isSubmitting ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Submitting...
            </>
          ) : (
            <>
              <Send className="mr-2 h-4 w-4" />
              Submit Answer
            </>
          )}
        </Button>
      </div>
    </div>
  );
}
