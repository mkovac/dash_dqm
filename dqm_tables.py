"""PROTOTYPE database tables for DQM results, on the same Base as logdb.py.

Kept in a separate file so logdb.py stays unchanged. Base.metadata.create_all(engine) after importing
this module creates them next to the logger's tables.
"""
import datetime
from typing import Optional

from sqlalchemy import ForeignKey, String, Text, Float, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from logdb import Base


class ChannelStatus(Base):
    """Known problematic channels: drawn dark red, and they do not make a run BAD."""
    __tablename__ = 'ecal_channel_status'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement='auto')
    sm: Mapped[str] = mapped_column(String(255))
    xtal: Mapped[int] = mapped_column()
    status: Mapped[str] = mapped_column(String(45))         # e.g. dead, noisy
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    since: Mapped[datetime.datetime]


class DqmResult(Base):
    """One analysed run: overall verdict, bad-channel counts and the summary file with the plot data."""
    __tablename__ = 'ecal_dqm_results'

    run_number: Mapped[int] = mapped_column(ForeignKey('run_info.run_number'), primary_key=True)
    run_type: Mapped[str] = mapped_column(String(45))
    verdict: Mapped[str] = mapped_column(String(10))        # GOOD / BAD
    n_bad: Mapped[int] = mapped_column()                    # bad channels that are not known ones
    n_known: Mapped[int] = mapped_column()                  # known problematic channels
    summary_file: Mapped[str] = mapped_column(String(255))  # file name inside dqm_config.DQM_DIR
    analysed_at: Mapped[datetime.datetime]


class DqmBadChannel(Base):
    """One failed check: a crystal, gain and quantity outside its range (or a known channel)."""
    __tablename__ = 'ecal_dqm_bad_channels'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement='auto')
    run_number: Mapped[int] = mapped_column(ForeignKey('run_info.run_number'))
    xtal: Mapped[int] = mapped_column()
    tower: Mapped[int] = mapped_column()
    ieta: Mapped[int] = mapped_column()
    iphi: Mapped[int] = mapped_column()
    gain: Mapped[str] = mapped_column(String(10))
    quantity: Mapped[str] = mapped_column(String(45))
    value: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(String(255))
    known: Mapped[bool] = mapped_column(Boolean)
