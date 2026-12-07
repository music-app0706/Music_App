import { Sparkles, X } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'

const STEPS = [
  {
    title: 'Tell us what you like',
    text: 'Name a few artists, describe a mood, or both.',
  },
  {
    title: 'Choose how niche to go',
    text: 'Slide toward "Only niche" for artists almost nobody has heard of.',
  },
  {
    title: 'Get 25 songs to discover',
    text: 'Each one says why it was picked. Rate them, share the link or download the list.',
  },
]

// Requests the engine handles well, to show what's possible. Picking one
// fills in the form; people still press "Make my playlist" themselves.
const EXAMPLES = [
  { label: 'Burial + Four Tet, late night', artists: ['Burial', 'Four Tet'], request: 'late night, nothing too famous' },
  { label: 'Shoegaze for a long drive', artists: [], request: 'shoegaze for a long drive' },
  { label: 'Fela Kuti, something to dance to', artists: ['Fela Kuti'], request: 'upbeat, something to dance to' },
]

// The "How SideStream works" card for first-time visitors: three steps and
// example requests to try. onTry gets the picked example.
export function HowItWorks({ onTry, onClose }) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <CardTitle className="text-lg">How SideStream works</CardTitle>
        <Button variant="ghost" size="icon-sm" aria-label="Close how it works" onClick={onClose}>
          <X aria-hidden="true" />
        </Button>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <ol className="grid gap-4 sm:grid-cols-3">
          {STEPS.map((step, index) => (
            <li key={step.title} className="flex gap-3 sm:flex-col sm:gap-2">
              <span className="grid size-6 shrink-0 place-items-center rounded-full bg-primary text-xs font-medium text-primary-foreground">
                {index + 1}
              </span>
              <div className="flex flex-col gap-0.5">
                <p className="text-sm font-medium">{step.title}</p>
                <p className="text-sm text-muted-foreground">{step.text}</p>
              </div>
            </li>
          ))}
        </ol>

        <div className="flex flex-col gap-2">
          <p className="flex items-center gap-1.5 text-sm font-medium">
            <Sparkles className="size-4" aria-hidden="true" />
            Not sure what to ask? Try one:
          </p>
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((example) => (
              <Button key={example.label} variant="outline" size="sm" onClick={() => onTry(example)}>
                {example.label}
              </Button>
            ))}
          </div>
        </div>

        <Button className="self-start" onClick={onClose}>
          Got it
        </Button>
      </CardContent>
    </Card>
  )
}
