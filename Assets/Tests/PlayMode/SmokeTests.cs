using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace Game.PlayMode.Tests
{
    public class SmokeTests
    {
        [UnityTest]
        public IEnumerator PlayMode_smoke_is_playing()
        {
            Assert.That(Application.isPlaying, Is.True);
            yield return null;
        }
    }
}
