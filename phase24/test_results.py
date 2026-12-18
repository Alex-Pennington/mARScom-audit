import unittest
from verify import timeline


def example():
    def poll(side,t):
        return dict(side=side,start=t,connected=t+2,entered=t+1,ready=t+4,done=t+8,
                    end=t+10,worker_wait=1,client_wait=2)
    return dict(commit=15,frame_ack=56,polls=[poll('receiver',10),poll('sender',25),poll('sender',45)])


class Timeline(unittest.TestCase):
    def test_commit_in_receiver(self):
        self.assertEqual(timeline(example()),dict(receiver=5,gap=15,admission=2,read=6,handler=8,response=4))

    def test_commit_in_sender(self):
        self.assertEqual(timeline(dict(example(),commit=51)),
                         dict(receiver=0,gap=0,admission=0,read=0,handler=2,response=2))

    def test_reject_invalid(self):
        for change in (dict(end=90),dict(ready=36),dict(side='other'),dict(client_wait=-1)):
            x=example()
            x['polls'][1].update(change)
            with self.assertRaises(ValueError):
                timeline(x)
        for field in example()['polls'][0].keys()-{'side'}:
            x=example()
            del x['polls'][0][field]
            with self.assertRaises(ValueError):
                timeline(x)
        with self.assertRaises(ValueError):
            timeline(dict(example(),commit=56))


if __name__=='__main__':
    unittest.main()
