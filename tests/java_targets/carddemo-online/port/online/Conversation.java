package com.gitgalaxy.modernized.online;

/** The rules of one screen program, a turn at a time. What a turn leaves in the session goes to the next one. */
public interface Conversation {

    /** The user comes from another screen: this one is still empty. */
    void open(Session session);

    /** The user pressed {@code key}; what they typed has been received. */
    void turn(Session session, String key);
}
