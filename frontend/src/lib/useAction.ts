import { useState } from "react";
import { errorMessage } from "./api";

/**
 * Busy flag and error text around an async action. `run` resolves to the action's result,
 * or undefined when it threw (the message then lands in `error`, and in `onError` if given).
 */
export function useAction(onError?: (message: string) => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async <T,>(action: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true);
    setError(null);
    try {
      return await action();
    } catch (err) {
      const message = errorMessage(err);
      setError(message);
      onError?.(message);
      return undefined;
    } finally {
      setBusy(false);
    }
  };

  return { busy, error, run };
}
