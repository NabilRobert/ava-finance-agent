// Indonesian, the first language: every message, from its six files.
import activity from './activity'
import agreement from './agreement'
import app from './app'
import pages from './pages'
import records from './records'
import setup from './setup'

export default { ...app, ...pages, ...records, ...activity, ...agreement, ...setup }
