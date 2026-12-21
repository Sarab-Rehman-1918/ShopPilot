import '@testing-library/jest-dom/vitest';
import 'vitest-axe/extend-expect';
import * as axeMatchers from 'vitest-axe/matchers';
import { afterEach, expect, vi } from 'vitest';
import { cleanup } from '@testing-library/react';

expect.extend(axeMatchers);
// jsdom does not implement canvas 2D; returning null avoids stderr noise from axe-core's ligature probe without disabling any axe rules.
HTMLCanvasElement.prototype.getContext = () => null;
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); window.sessionStorage.clear(); });
