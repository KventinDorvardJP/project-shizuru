const { parseArgs } = require('node:util');

function parseOptions(args) {
  const logging = args.filter(arg => arg === '--log' || arg.startsWith('--log='));
  if (logging.length > 1 || logging.some(arg => !['--log', '--log=failed'].includes(arg))) {
    throw new Error('Specify at most one logging option: --log or --log=failed.');
  }
  const { values } = parseArgs({
    args: args.map(arg => arg === '--log=failed' ? '--log' : arg),
    options: {
      help: { type: 'boolean', short: 'h' },
      'full-client': { type: 'boolean' },
      indices: { type: 'boolean' },
      'no-status': { type: 'boolean' },
      'no-boundaries': { type: 'boolean' },
      log: { type: 'boolean' },
    },
  });
  return { ...values, log: values.log ? (logging[0] === '--log=failed' ? 'failed' : 'full') : undefined };
}

module.exports = { parseOptions };
