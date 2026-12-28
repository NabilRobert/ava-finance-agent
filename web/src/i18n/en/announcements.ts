// English, the admin's Pengumuman: the same keys as ../id/announcements.ts, checked by its type.
// A count with two forms ("1 person | {n} people") is picked by the number given.
import type announcementsId from '../id/announcements'

const announcements: typeof announcementsId = {
  announcements: {
    write: 'Write an announcement',
    loadFailed: 'Announcements couldn’t be loaded.',
    loadFailedNote: 'Nothing has changed. Try again in a moment.',
    empty: 'No announcements yet.',
    emptyNote: 'An announcement shows in everyone’s bell, and a big one is also sent by chat.',
    kinds: { small: 'Small update', big: 'Big update', maintenance: 'Maintenance' },
    kindNotes: {
      small: 'In the bell only.',
      big: 'In the bell, on Telegram straight away, and on WhatsApp with the next message to each person.',
      maintenance: 'Like a big update, and it ends by itself at the time you pick.',
    },
    states: { draft: 'Draft', live: 'Live', ended: 'Ended', taken_down: 'Taken down' },
    dates: {
      created: 'Written {date}',
      published: 'Published {date}',
      endsAt: 'Ends {date}',
      takenDown: 'Taken down {date}',
    },
    told: {
      telegram: 'Telegram: {sent} sent, {gone} couldn’t be reached, {waiting} waiting',
      whatsapp: 'WhatsApp: {sent} sent, {waiting} waiting for their next message',
    },
    actions: { edit: 'Edit', preview: 'Preview', delete: 'Delete', takeDown: 'Take down' },
    confirm: {
      delete: 'Delete this draft?',
      deleteYes: 'Delete',
      takeDown: 'Take this announcement down?',
      takeDownYes: 'Take down',
      leavesBell: 'It leaves everyone’s bell.',
      dropsUnsent: 'Chat messages not sent yet are dropped.',
      sentStays: 'Messages already sent can’t be taken back.',
    },
    form: {
      headingNew: 'New announcement',
      headingEdit: 'Edit the draft',
      kind: 'Kind',
      endsAt: 'Ends at',
      endsAtNote: 'By your device’s clock.',
      endsAtMissing: 'Pick when the maintenance ends.',
      sections: { id: 'Indonesian', en: 'English (optional)', ja: 'Japanese (optional)' },
      fallbackNotes: {
        id: 'Required. This text is used where another language is left blank.',
        en: 'Left blank, English readers get the Indonesian text.',
        ja: 'Left blank, Japanese readers get the English text, or the Indonesian one if that is blank too.',
      },
      title: 'Title',
      body: 'Text',
      plainText: 'Plain text only: a one-line title, no formatting.',
      count: '{n} / {limit}',
      problems: { empty: 'Required.', too_long: 'At most {limit} characters.' },
      save: 'Save draft',
    },
    preview: {
      heading: 'Preview',
      readAs: 'See it as a reader of',
      bell: 'In the bell',
      chat: 'The Telegram and WhatsApp message',
      until: 'Until {date}',
      where: 'Where it goes',
      whereBell: 'The bell: everyone who opens the web.',
      whereTelegram: 'Telegram: {n} person, straight away. | Telegram: {n} people, straight away.',
      whereWhatsApp: 'WhatsApp: {n} person, with their next message. | WhatsApp: {n} people, with their next message.',
      bellOnly: 'No chat message: a small update is in the bell only.',
      languages: 'Readers’ languages',
      languageRow:
        '{n} person reads {language}: they get the {shown} text. | {n} people read {language}: they get the {shown} text.',
      cantTakeBack:
        'A chat message once sent can’t be taken back. Taking the announcement down later only removes it from the bell and drops the messages not sent yet.',
      publish: 'Publish',
      back: 'Back',
    },
    languageNames: { id: 'Indonesian', en: 'English', ja: 'Japanese' },
    refusals: {
      changed:
        'This announcement was edited since the preview opened, so the preview is reloaded. Check it again, then publish.',
      not_a_draft: 'This announcement isn’t a draft any more, so it can’t be edited, deleted or published.',
      plans_off: 'Plans aren’t on yet, so announcements can’t be published.',
      ends_at_past: 'Its end time has passed. Edit the draft and pick a time still to come.',
      ends_at_required: 'Maintenance needs an end time.',
      ends_at_not_allowed: 'Only maintenance has an end time.',
      not_live: 'This announcement isn’t live any more, so the list is reloaded.',
    },
    done: {
      saved: 'Draft saved.',
      published: 'Published.',
      deleted: 'Draft deleted.',
      takenDown: 'Taken down from the bell.',
    },
  },
}

export default announcements
