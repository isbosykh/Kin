namespace Game.Core
{
    public readonly struct CommandId
    {
        public string Value { get; }

        public CommandId(string value)
        {
            Value = value ?? string.Empty;
        }

        public bool IsEmpty => string.IsNullOrEmpty(Value);
    }
}
