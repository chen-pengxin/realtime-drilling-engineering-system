const transientStatuses = new Set([502, 503, 504])

// Only retry reads that failed while a service was unavailable.
export async function retryDrillingRead(read, stillNeeded = () => true) {
  for (const delay of [350, 1000, null]) {
    try {
      return await read()
    } catch (error) {
      const {status, data} = error?.response || {}
      const proxyUnavailable = status === 500 && data === ''
      const transient = transientStatuses.has(status) || proxyUnavailable || error?.code === 'ERR_NETWORK'
      if (!transient || delay === null || !stillNeeded()) throw error
      await new Promise(resolve => setTimeout(resolve, delay))
      if (!stillNeeded()) throw error
    }
  }
}
