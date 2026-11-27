import { useEffect } from 'react';
import { useBlocker } from 'react-router-dom';

export function useUnsavedChangesPrompt(when: boolean, message = 'You have unsaved changes. Leave anyway?') {
  useEffect(() => {
    if (!when) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = message;
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [when, message]);

  const blocker = useBlocker(when);

  useEffect(() => {
    if (blocker.state === 'blocked') {
      const ok = window.confirm(message);
      if (ok) blocker.proceed();
      else blocker.reset();
    }
  }, [blocker, message]);
}
