using Game.Core;
using NUnit.Framework;

namespace Game.Core.EditMode.Tests
{
    public class CommandIdTests
    {
        [Test]
        public void Null_value_creates_empty_command_id()
        {
            var id = new CommandId(null);
            Assert.That(id.IsEmpty, Is.True);
            Assert.That(id.Value, Is.EqualTo(string.Empty));
        }
    }
}
