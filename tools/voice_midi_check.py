"""Offline MIDI checks for the Voices regression tests."""
from build_rhythm_space import require
from native_mode_qa import NativeModeFixture
from test_domino_ui import DominoMenuFixture, EXTRA, STEPS, ENCODERS
from unicorn.arm_const import UC_ARM_REG_LR


def setup(image,mode,seq):
    outcomes=[]
    for event in (0,-1,1,128):
        m=DominoMenuFixture(image,seq,mode=mode)
        m.byte(EXTRA+0x33,7)
        m.byte(EXTRA+0x34,7)
        m.byte(0x200092c4,0x15)
        if event==128:
            m.byte(m.u32(0x20006e54+4),128)
        else:
            m.byte(ENCODERS+1,event)
        m.call(0x080081a4,m.seq,255)
        outcomes.append((m.read(m.seq,0x638),m.read(EXTRA,1200),m.read(STEPS,0x1f00),
                         m.labels(),m.values()))
    require(all(x==outcomes[0] for x in outcomes),"Knob 2 changed Setup data")
    require(m.labels()[1]=="-","Setup 3 slot is occupied")
    return m.labels()

def trace(image,mode):
    m=NativeModeFixture(image,mode,2,3)
    m.half(m.seq+0x5e4,65535)
    m.word(0x200092c8,1000)
    edges=[]
    def observer(kind):
        def capture(t,args):
            edges.append(dict(event=kind,site=hex(t.uc.reg_read(UC_ARM_REG_LR)-5),
                              channel=args[0]+1,pitch=args[1]))
        return capture
    m.stub(0x802907c,observer("on"))
    m.stub(0x8028ff8,observer("off"))
    m.start()
    # Diagnostic only, deliberately bypass the UI. Identify whether Stop
    # reads the current base or a latched copy of the attack address.
    m.byte(m.seq+0x2e4,7)
    m.button(21)
    on=[e for e in edges if e["event"]=="on"]
    off=[e for e in edges if e["event"]=="off"]
    require(len(on)==len(off)==3 and sorted(e["pitch"] for e in on)==
            sorted(e["pitch"] for e in off),"Unexpected pitch group")
    require(all(e["channel"]==3 for e in on) and all(e["channel"]==8 for e in off),
            "Unexpected release channel")
    return edges
