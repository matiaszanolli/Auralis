# Auralis Frontend Test Suite

Complete testing infrastructure for the Auralis web frontend using Vitest and React Testing Library.

## Quick Start

Run these commands from `auralis-web/frontend/`.

```bash
# Run all tests in watch mode
pnpm test

# Run tests once
pnpm run test:run

# Whole suite in one pass (2GB heap; the plain run can OOM)
pnpm run test:memory

# Run tests with UI
pnpm run test:ui

# Run tests with coverage report
pnpm run test:coverage

# Run specific test file (positional path filter)
pnpm test Sidebar.test.tsx

# Run tests whose name matches a pattern
pnpm test -t "player"
```

## Test Structure

The test support files live under `src/test/`. The directories below contain the shared setup, fixtures, and tests of the helpers themselves.

```text
src/test/
├── README.md
├── __tests__/
│   └── mswUnhandled.5681.test.ts
├── a11y.ts
├── contrast.ts
├── mocks/
│   ├── __tests__/
│   │   ├── fixtureSource.test.ts
│   │   └── websocket.test.ts
│   ├── handlers.ts
│   ├── mockData.ts
│   ├── server.ts
│   └── websocket.ts
├── setup.ts
├── test-utils.tsx
├── unhandledRequests.ts
└── utils/
    ├── TestProviders.tsx
    └── test-helpers.ts
```

Look next to the code under test for examples of a [component](../components/__tests__/Sidebar.test.tsx), a [hook](../hooks/api/__tests__/useRestAPI.test.ts), and a [shared component](../components/shared/__tests__/ConnectionStatusIndicator.test.tsx).

## Writing Tests

Each example can run in its own `.test.tsx` file under `src/test/__tests__/`.
Import rendering and query helpers from `@/test/test-utils`. It re-exports
React Testing Library and wraps `render` with the app providers.

### Basic Component Test

```tsx
import { expect, it } from 'vitest'
import { render, screen } from '@/test/test-utils'

it('announces an empty queue', () => {
  render(<p role="status">Queue empty</p>)
  expect(screen.getByRole('status')).toHaveTextContent('Queue empty')
})
```

### Testing with User Interactions

```tsx
import { expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'
import { render, screen } from '@/test/test-utils'

it('starts playback once per click', async () => {
  const user = userEvent.setup()
  const handleClick = vi.fn()
  render(<button onClick={handleClick}>Play</button>)

  await user.click(screen.getByRole('button', { name: 'Play' }))
  expect(handleClick).toHaveBeenCalledTimes(1)
})
```

### Testing Async Behavior

```tsx
import { useEffect, useState } from 'react'
import { expect, it } from 'vitest'
import { render, screen, waitFor } from '@/test/test-utils'

function LibraryStatus() {
  const [status, setStatus] = useState('Loading')
  useEffect(() => {
    const timer = setTimeout(() => setStatus('Ready'), 10)
    return () => clearTimeout(timer)
  }, [])
  return <p role="status">{status}</p>
}

it('announces when the library is ready', async () => {
  render(<LibraryStatus />)
  expect(screen.getByRole('status')).toHaveTextContent('Loading')
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Ready'))
})
```

### Testing Hooks

```tsx
import { useState } from 'react'
import { expect, it } from 'vitest'
import { act, renderHook } from '@/test/test-utils'

it('updates the volume', () => {
  const { result } = renderHook(() => useState(50))
  const [, setVolume] = result.current
  act(() => setVolume(75))
  expect(result.current[0]).toBe(75)
})
```

### Mocking API Calls

`src/test/setup.ts` starts [MSW](https://mswjs.io/) and resets handlers between tests.
The default handlers in `mocks/handlers.ts` use fixtures from `mocks/mockData.ts`.
Use `server.use()` to override an endpoint for one test. Replacing `global.fetch`
would bypass MSW.

```tsx
import { expect, it } from 'vitest'
import { http, HttpResponse } from 'msw'
import { server } from '@/test/mocks/server'

it('simulates a library outage', async () => {
  const url = 'http://localhost:8765/api/library/tracks'
  server.use(http.get(url, () => HttpResponse.json({ error: 'Offline' }, { status: 503 })))
  const response = await fetch(url)
  expect(response.status).toBe(503)
  expect(await response.json()).toEqual({ error: 'Offline' })
})
```

### Mocking WebSocket

```tsx
import { expect, it } from 'vitest'
import { MockWebSocket, OPEN } from '@/test/mocks/websocket'
import { waitFor } from '@/test/test-utils'

it('receives a player update', async () => {
  const socket = new MockWebSocket('ws://localhost/ws')
  const messages: string[] = []
  socket.onmessage = event => messages.push(event.data)
  await waitFor(() => expect(socket.readyState).toBe(OPEN))
  const update = { type: 'player_state', data: { isPlaying: true } }
  socket.simulateMessage(update)
  expect(messages).toEqual([JSON.stringify(update)])
  socket.close()
})
```

## Best Practices

### ✅ Do

- **Use meaningful test descriptions** - Describe what the test does, not how
- **Test user behavior** - Test from the user's perspective
- **Use semantic queries** - Prefer `getByRole`, `getByLabelText` over `getByTestId`
- **Clean up after tests** - Use `beforeEach`/`afterEach` for setup/teardown
- **Mock external dependencies** - Mock API calls, WebSocket, timers
- **Test edge cases** - Empty states, errors, loading states
- **Keep tests isolated** - Each test should be independent

### ❌ Don't

- **Don't test implementation details** - Test behavior, not internal state
- **Don't use snapshots excessively** - They're brittle and hard to maintain
- **Don't make tests depend on each other** - Each test should run independently
- **Don't test third-party libraries** - Trust they work, test your usage
- **Don't ignore act() warnings** - They indicate async state updates

## Coverage Goals

These targets are aspirational. Vitest does not enforce coverage thresholds.

- **Components**: 80%+ coverage
- **Hooks**: 90%+ coverage
- **Utils**: 95%+ coverage
- **Overall**: 70%+ coverage

Critical paths that must be tested:
- Player controls and state management
- Library management (tracks, albums, artists)
- Processing job submission and progress
- WebSocket connection and real-time updates
- Error handling and edge cases

## Testing Philosophy

1. **Test behavior, not implementation** - Focus on what the user sees and does
2. **Write tests that give confidence** - Test the critical paths first
3. **Keep tests simple and readable** - Tests are documentation
4. **Fast feedback loop** - Tests should run quickly
5. **Maintainable tests** - Easy to update when code changes

## Common Patterns

- For forms, fill fields with `user.type`, click the submit button, and check the submitted data.
- For conditional rendering, use `queryByRole` to check that an alert is absent after recovery.
- For lists, check both the item count and the accessible names in display order.

## Debugging Tests

```bash
# Run tests in debug mode
pnpm test --inspect

# Run tests with verbose output
pnpm test --reporter=verbose

# Run a single test file
pnpm test Sidebar.test.tsx

# Update snapshots
pnpm test -u

# Clear cache and run tests
pnpm exec vitest --clearCache && pnpm test
```

## CI/CD Integration

`.github/workflows/frontend-test.yml` runs `pnpm run test:ci`, then judges
the report with `pnpm run test:baseline -- --strict-stale` against
`test-baseline.json` (empty, so any failure is new) and runs the weak-assertion
gate (`pnpm run test:weak`). See `docs/frontend/testing/TESTING_COMMANDS.md`.

## Resources

- [Vitest Documentation](https://vitest.dev/)
- [React Testing Library](https://testing-library.com/react)
- [Testing Library Queries](https://testing-library.com/docs/queries/about)
- [Common Testing Mistakes](https://kentcdodds.com/blog/common-mistakes-with-react-testing-library)

## Suggested Next Steps

1. **Add more component tests** - Aim for 80%+ component coverage
2. **Test integration flows** - Multi-component interactions
3. **Add E2E tests** - Consider Playwright/Cypress for full user flows
4. **Improve mock data** - Make mocks more realistic
5. **Add visual regression tests** - Consider Chromatic/Percy
