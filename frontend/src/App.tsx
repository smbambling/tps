import { Button } from '@/components/ui/button'

export default function App() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="flex items-center justify-between border-b px-4 py-2">
        <h1 className="text-sm font-semibold">TPS</h1>
        <Button size="sm" variant="outline" disabled>
          Rebuild report
        </Button>
      </header>
    </div>
  )
}
