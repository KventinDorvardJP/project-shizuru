using System.Diagnostics;

internal sealed class RewriteInput
{
    private long expires;
    private long deadline;
    private Point? pointer;
    public int LastGate { get; private set; }
    public bool Enabled { get; private set; }
    public bool Fresh => Stopwatch.GetTimestamp() < deadline && DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() < expires;

    public bool Renew(int gate, bool enabled, long until)
    {
        // Check the old deadline here too. A queued renewal can run before the
        // next timer tick, but can never re-open a revoked or expired gate.
        if (gate == LastGate)
        {
            if (!Fresh || enabled != Enabled || until < expires) return false;
            if (until == expires) return true;
        }
        LastGate = gate;
        Enabled = enabled;
        long now = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        if (until <= now) return false;
        expires = until;
        // Cap local lifetime to the same 300 ms as the native-map host, even
        // if the system clock moves backwards after the map was sent.
        deadline = Stopwatch.GetTimestamp() + Math.Min(300, until - now) * Stopwatch.Frequency / 1000;
        return true;
    }

    public void Retire() => deadline = 0;

    public void ResetPointer() => pointer = null;

    public Point? Sample(Point local)
    {
        if (pointer == local) return null;
        return pointer = local;
    }
}
